**CC:** 先看看仓库现有结构和 README。

`tool: Bash` args≈{"command": "find /home/claude-user/workspace/algorithm_practice -maxdepth 2 -type f -name \"*.cc\" | sort && echo \"---\" && ls /home/claude-user/workspace/algorithm_practice", "description": "List a

`tool: Bash` args≈{"command": "find /home/claude-user/workspace/algorithm_practice -name \"README.md\" | head -5", "description": "Find README files"}

`tool: Bash` args≈{"command": "find /home/claude-user/workspace/algorithm_practice -maxdepth 3 -type d | sort", "description": "List all directories"}

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/README.md"}

**CC:** 看一下现有题目的代码风格和 CMakeLists.txt 结构。

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/array/maximum_subarray"}

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/array/CMakeLists.txt"}

`tool: Bash` args≈{"command": "ls /home/claude-user/workspace/algorithm_practice/array/maximum_subarray/ && ls /home/claude-user/workspace/algorithm_practice/array/remove_duplicates/", "description": "List files in alg

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/link/reverse_linked_list"}

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/array/maximum_subarray/max_subarray.cc"}

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/array/maximum_subarray/CMakeLists.txt"}

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/link/reverse_linked_list/reverse.cc"}

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/link/CMakeLists.txt"}

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/string/CMakeLists.txt"}

**CC:** 现在清楚了结构。现有题目覆盖了双指针、二分、Kadane、链表操作等，我来补两道经典题型：

1. **Array: Two Sum**（#1）—— 哈希表，补上"键值映射"这个思路
2. **Link: Linked List Cycle**（#141）—— Floyd 快慢指针，补上"环检测"

同时顺手把 `maximum_subarray` 加进 `array/CMakeLists.txt`（目录存在但漏了），以及补全 README 索引。

开始写代码：

`tool: Write` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/array/two_sum/two_sum.cc", "content": "/**\n * Two Sum  (LeetCode #1)\n * Given an array of integers nums and an integer target, return in

`tool: Write` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/array/two_sum/CMakeLists.txt", "content": "add_executable(two_sum two_sum.cc)\n"}

`tool: Write` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/link/linked_list_cycle/cycle.cc", "content": "/**\n * Linked List Cycle  (LeetCode #141)\n * Given head of a linked list, return true if t

`tool: Write` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/link/linked_list_cycle/CMakeLists.txt", "content": "add_executable(linked_list_cycle cycle.cc)\n"}

**CC:** 现在更新三处 CMakeLists.txt 和 README：

`tool: Edit` args≈{"replace_all": false, "file_path": "/home/claude-user/workspace/algorithm_practice/array/CMakeLists.txt", "old_string": "add_subdirectory(remove_duplicates)\nadd_subdirectory(scatter_sorted_array)\na

`tool: Edit` args≈{"replace_all": false, "file_path": "/home/claude-user/workspace/algorithm_practice/link/CMakeLists.txt", "old_string": "add_subdirectory(add_two_numbers)\nadd_subdirectory(merge_two_sorted_lists)\nad

`tool: Write` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/README.md", "content": "# algorithm_practice\n\nDaily algorithm practice in C++. Each problem provides multiple solutions with complexity 

**CC:** 验证一下构建是否正常：

`tool: Bash` args≈{"command": "cd /home/claude-user/workspace/algorithm_practice/build && cmake .. -DCMAKE_BUILD_TYPE=Debug -DBUILD_TESTS=OFF 2>&1 | tail -5 && cmake --build . --target two_sum linked_list_cycle 2>&1", 

`tool: Bash` args≈{"command": "cd /home/claude-user/workspace/algorithm_practice && ./build/bin/two_sum && echo \"---\" && ./build/bin/linked_list_cycle", "description": "Run both new programs"}

**CC:** 全部输出正确。总结一下做了什么：

**新增两题：**
- `array/two_sum/` — Two Sum (#1)，两种解法：暴力 O(n²) vs 哈希表 O(n)
- `link/linked_list_cycle/` — Linked List Cycle (#141)，两种解法：哈希集合 O(n)空间 vs Floyd 快慢指针 O(1)空间

**顺手修了：**
- `array/CMakeLists.txt` 补上了漏掉的 `maximum_subarray`

**README** 从 2 行空壳变成完整的分类索引表，含 LeetCode 编号、文件链接、核心技术和复杂度。