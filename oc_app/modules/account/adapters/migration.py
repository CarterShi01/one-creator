"""Strict owner conversion. Called only by explicit offline migration tooling."""
from datetime import datetime
import re

from . import users, credentials, device_authorizations as devices
from .sql_store import encode


def fail():
	raise ValueError('invalid Account source row (sensitive values suppressed)')


def timestamp(value, *, optional=False):
	if value is None and optional:
		return
	try:
		parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
		if parsed.tzinfo is None:
			fail()
	except (TypeError, AttributeError, ValueError):
		fail()


def digest(value, *, optional=False):
	if value is None and optional:
		return
	if not isinstance(value, str) or not re.fullmatch('[0-9a-f]{64}', value):
		fail()


def convert(documents):
	if set(documents) != {'users', 'credentials', 'devices'}:
		fail()
	account, credential, device = (documents[k] for k in ('users','credentials','devices'))
	if (not isinstance(account, dict) or account.get('schema_version') not in (1,2)
			or set(account) != {'schema_version','users','invites'}):
		fail()
	for doc, schema, key in ((credential,'oc.account-credentials/1','credentials'),
							 (device,devices.SCHEMA,'authorizations')):
		if not isinstance(doc, dict) or doc.get('schema') != schema or set(doc) != {'schema',key}:
			fail()
	result = {'oc_account_user': account['users'], 'oc_account_invite': account['invites'],
			  'oc_account_credential': credential['credentials'], 'oc_account_device': device['authorizations']}
	for rows in result.values():
		if not isinstance(rows,list) or any(not isinstance(row,dict) for row in rows):
			fail()
	ids = set()
	for row in result['oc_account_user']:
		allowed={'id','display_name','role','status','password','session_epoch','permission_profile',
				 'permission_overrides','permission_revision','created_at','activated_at','last_login_at','preferences'}
		if set(row)-allowed: fail()
		try:
			uid = users.check_user_id(row.get('id'))
			users._normalize_permission_fields(row)
		except (ValueError, RuntimeError):
			fail()
		if uid in ids or row.get('role') not in users.ROLES or row.get('status') not in users.STATUSES:
			fail()
		ids.add(uid)
		if type(row.get('session_epoch')) is not int or row['session_epoch'] < 1:
			fail()
		if not isinstance(row.get('display_name'),str):
			fail()
		for key in ('created_at','activated_at','last_login_at'):
			timestamp(row.get(key), optional=key!='created_at')
		pw = row.get('password')
		if pw is not None:
			if not isinstance(pw,dict) or pw.get('algo') != 'scrypt':
				fail()
			if set(pw) != {'algo','salt','hash','n','r','p','dklen'}:
				fail()
			if any(type(pw.get(k)) is not int or pw[k]<=0 for k in ('n','r','p','dklen')):
				fail()
			try:
				if not bytes.fromhex(pw['salt']) or len(bytes.fromhex(pw['hash'])) != pw['dklen']:
					fail()
			except (TypeError, ValueError):
				fail()
		if row.get('status') == 'active' and pw is None:
			fail()
	seen_invites, seen_hashes = set(), set()
	for row in result['oc_account_invite']:
		if set(row) != {'user_id','code_hash','issued_at','expires_at','used_at'}:
			fail()
		if row['user_id'] not in ids or row['user_id'] in seen_invites:
			fail()
		seen_invites.add(row['user_id'])
		digest(row['code_hash'])
		if row['code_hash'] in seen_hashes:
			fail()
		seen_hashes.add(row['code_hash'])
		for key in ('issued_at','expires_at','used_at'):
			timestamp(row[key], optional=key=='used_at')
	hashes, live = set(), set()
	for row in result['oc_account_credential']:
		allowed={'hash','label','owner','engine','kind','issued_at','expires_at','revoked','projects','last_seen','migrated'}
		if set(row)-allowed: fail()
		digest(row.get('hash'))
		if (row['hash'] in hashes or row.get('owner') not in ids
				or not credentials.LABEL.fullmatch(str(row.get('label','')))
				or row.get('engine') not in credentials.ENGINES or row.get('kind') not in credentials.KINDS
				or type(row.get('revoked')) is not bool):
			fail()
		hashes.add(row['hash'])
		key = (row['owner'],row['kind'],row['label'])
		if not row['revoked']:
			if key in live: fail()
			live.add(key)
		if not isinstance(row.get('projects'),list) or any(not isinstance(p,str) for p in row['projects']):
			fail()
		for k in ('issued_at','expires_at','last_seen'):
			timestamp(row.get(k), optional=k!='issued_at')
		if any(k in row for k in ('token','secret','plaintext')): fail()
	codes, authorizations = set(), set()
	fields = {'user_code','code_challenge','authorization_code_hash','agent','machine_ref',
			  'machine_label','project_hint','created_at','expires_at','approved_by','approved_at','consumed_at'}
	for row in result['oc_account_device']:
		if set(row) != fields: fail()
		if (not devices.USER_CODE.fullmatch(str(row['user_code'])) or row['user_code'] in codes
				or not devices.CODE_CHALLENGE.fullmatch(str(row['code_challenge']))
				or row['agent'] not in devices.AGENTS
				or not devices.MACHINE_REF.fullmatch(str(row['machine_ref']))
				or not devices.DISPLAY.fullmatch(str(row['machine_label']))):
			fail()
		codes.add(row['user_code'])
		digest(row['authorization_code_hash'],optional=True)
		if row['authorization_code_hash']:
			if row['authorization_code_hash'] in authorizations: fail()
			authorizations.add(row['authorization_code_hash'])
		if row['approved_by'] is not None and row['approved_by'] not in ids: fail()
		if bool(row['approved_by']) != bool(row['approved_at']): fail()
		if row['authorization_code_hash'] and not row['approved_by']: fail()
		if row['consumed_at'] and not row['authorization_code_hash']: fail()
		if row['project_hint'] and not devices.PROJECT_HINT.fullmatch(str(row['project_hint'])): fail()
		for k in ('created_at','expires_at','approved_at','consumed_at'):
			timestamp(row[k],optional=k in ('approved_at','consumed_at'))
	# TTL dates are copied verbatim, never renewed during conversion.
	return {table:[encode(table,row) for row in rows] for table,rows in result.items()}