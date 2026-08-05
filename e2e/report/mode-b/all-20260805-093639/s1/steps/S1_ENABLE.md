**CC:** 先把现有的父级 CMakeLists.txt 都读一遍，搞清楚缺了哪些 `add_subdirectory`。

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/link/CMakeLists.txt"}

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/string/CMakeLists.txt"}

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/array/CMakeLists.txt"}

**CC:** 找到缺口了，再确认一下新目录里的 CMakeLists.txt 内容。

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/string/valid_parentheses/CMakeLists.txt"}

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/string/longest_palindrome/CMakeLists.txt"}

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/array/maximum_subarray/CMakeLists.txt"}

**CC:** 清楚了。缺口是：
- `string/CMakeLists.txt` 少了 `valid_parentheses` 和 `longest_palindrome`
- `array/CMakeLists.txt` 少了 `maximum_subarray`
- `link/CMakeLists.txt` 已完整

一并补上：

`tool: Edit` args≈{"replace_all": false, "file_path": "/home/claude-user/workspace/algorithm_practice/string/CMakeLists.txt", "old_string": "add_subdirectory(atoi)\nadd_subdirectory(str_str)\nadd_subdirectory(vaild_pal

`tool: Edit` args≈{"replace_all": false, "file_path": "/home/claude-user/workspace/algorithm_practice/array/CMakeLists.txt", "old_string": "add_subdirectory(remove_duplicates)\nadd_subdirectory(scatter_sorted_array)\na

**CC:** 现在跑一遍构建验证：

`tool: Bash` args≈{"command": "cmake -B build -S . -DCMAKE_BUILD_TYPE=Release 2>&1 | tail -20", "description": "Configure CMake build"}

`tool: Bash` args≈{"command": "cmake --build build 2>&1 | tail -30", "description": "Build all targets"}

**CC:** 全部构建成功（100%）。只有一些 `-Wunused-parameter` 和 `strncpy` 截断的警告，是已有代码里的，不影响构建。

**做了什么：**
- `string/CMakeLists.txt` 补了 `valid_parentheses` 和 `longest_palindrome`
- `array/CMakeLists.txt` 补了 `maximum_subarray`
- `link/CMakeLists.txt` 已完整，未改动

现在根目录一条 `cmake --build build` 可以编译所有题目。