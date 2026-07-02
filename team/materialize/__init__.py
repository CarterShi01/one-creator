# team/materialize —— OC 团队声明的编译/分发/安装引擎(ADR 0055)。
#
# 唯一公共门 = api(见 api.py)。外部消费者(team-ops / brain-mcp / e2e / gateway /
# workflows)一律 `from materialize import api`,不再 sys.path.insert 深捅内部路径。
# 内部子目录(resolve/render/assemble/check/views/install/...)怎么重排是引擎自己的事;
# 门的签名稳定 —— 这是本包存在的全部意义(耦合在契约上,不在文件路径上)。
