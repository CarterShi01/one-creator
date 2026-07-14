`tool: Bash` args≈{"command": "which cppcheck && cppcheck --version", "description": "Check if cppcheck is installed"}

`tool: Bash` args≈{"command": "apt-cache policy cppcheck 2>/dev/null | head -5; echo \"---sudo check---\"; sudo -n true 2>&1", "description": "Check cppcheck package availability and sudo access"}

**CC:** 这活不需要开任何 OC skill/mcp——cppcheck 就是个普通命令行工具,不在 team 资源候选范围内(装备面这次不适用)。

但环境里还没装 cppcheck,apt 里有 `2.13.0-2ubuntu3` 可装,需要 `sudo apt install cppcheck`(改系统环境,而且 sudo 需要密码,我这边跑不了免密)。要我尝试 `sudo apt install -y cppcheck` 吗?需要你在弹出的密码提示里输入,或者你有其他偏好的安装方式(如已有二进制/其他包管理器)?