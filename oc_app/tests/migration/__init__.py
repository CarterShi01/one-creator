"""The evidence that the Team translation kept what it was supposed to keep.

`baseline.json` is the resolved declaration as it stood before the refactor, and
`check_team_translation.py` compares every translated profile against it:
identity exactly, equipment only shrinking into losses that are named with a
reason. Run it as long as that comparison is still worth making.

The three generators that produced the translation are gone — they read layers
this refactor removed and could not run again. Their output is committed, which
is what a generator is for.

Delete this package once the comparison has served its purpose; the baseline is
a snapshot of something that no longer exists, so it will not stay true as the
roster legitimately moves on.
"""
