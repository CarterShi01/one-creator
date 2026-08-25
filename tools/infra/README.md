# Infra 声明的开发工具

不是领域代码,是**对着声明跑的脚本**。领域代码(模型 · 读取 · Role)在
`oc_app/modules/infra/`;可执行的投影契约测试在 `oc_app/tests/`。

```
tools/infra/
├── validate.py                schema + 跨表外键 + 图完整性 —— 声明闸
└── gen_system_view.py         声明 → docs/generated 全景投影,`--check` 守漂移

oc_app/tests/
├── check_infra_edges.py       关系投影的红绿例(六种边、桥端口、自环、派生≠声明)
├── check_infra_expectations.py 断言模型的红绿例(一节点多断言、declared 是 null-object)
└── check_infra_procedures.py  规程的红绿例(每个 exemplar 的差集必须恒为空)
```

## 两道闸,分工不同

```
validate.py            声明合法吗?      schema + 外键 + 图引用完整性
check_infra_*.py       投影正确吗?      在合成声明上验派生,不在活数据上
```

第二条为什么用合成声明:活数据里某类边掉到零是**正常的声明演进**,不是派生坏了。
两者合成一条断言,真的坏掉时就分辨不出来了 —— `check_infra_edges.py` 的 `_fixture_kinds()`
就是为这件事存在的。

## `validate.py` 会红在什么上

- schema 不合法、跨表外键断掉(需要 `jsonschema`)
- `declared_in` 指向仓内不存在、且未被 gitignore 的路径
- 网关路由到一个落不到任何 infra 对象的主机
- critical 对象没有任何断言看着它
- **`known_gaps.yaml` 登记了一条已不再出现的缺口** —— 棘轮的另一半,防止那张表只进不出

未登记的缺口红,登记过的缺口绿但有名有姓。见
`oc_app/modules/infra/adapters/declaration_data/core/known_gaps.yaml`。

## 怎么跑

```bash
python3 tools/infra/validate.py
python3 oc_app/tests/check_infra_edges.py
python3 oc_app/tests/check_infra_expectations.py
python3 oc_app/tests/check_infra_procedures.py
python3 tools/infra/gen_system_view.py          # 重生成全景
python3 tools/infra/gen_system_view.py --check  # 守漂移
```

CI 见 `.github/workflows/infra-validate.yml`。**体检不在这里** —— 对照现实的探测只能在宿主跑，
入口是 [`ops/observe/doctor.py`](../../../../ops/observe/doctor.py)；它只消费本域声明，不反向拥有声明。
