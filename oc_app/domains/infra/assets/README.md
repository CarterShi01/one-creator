# `assets/` — Infra 声明的校验与投影

不是领域代码,是**对着声明跑的脚本**。领域代码(模型 · 读取 · Role)在
[`../infrastructure/declarations.py`](../infrastructure/declarations.py) 与 `../controllers/`。

```
infra-ops/
├── validate.py                schema + 跨表外键 + 图完整性 —— 唯一的闸
├── selftest_edges.py          关系投影的红绿例(六种边、桥端口、自环、派生≠声明)
├── selftest_expectations.py   断言模型的红绿例(一节点多断言、declared 是 null-object)
└── selftest_procedures.py     规程的红绿例(每个 exemplar 的差集必须恒为空)
views/
└── gen_system_view.py         声明 → ../README.md 的全景表,`--check` 守漂移
```

## 两道闸,分工不同

```
validate.py            声明合法吗?      schema + 外键 + 图引用完整性
selftest_*.py          投影正确吗?      在合成声明上验派生,不在活数据上
```

第二条为什么用合成声明:活数据里某类边掉到零是**正常的声明演进**,不是派生坏了。
两者合成一条断言,真的坏掉时就分辨不出来了 —— `selftest_edges.py` 的 `_fixture_kinds()`
就是为这件事存在的。

## `validate.py` 会红在什么上

- schema 不合法、跨表外键断掉(需要 `jsonschema`)
- `declared_in` 指向仓内不存在、且未被 gitignore 的路径
- 网关路由到一个落不到任何 infra 对象的主机
- critical 对象没有任何断言看着它
- **`known_gaps.yaml` 登记了一条已不再出现的缺口** —— 棘轮的另一半,防止那张表只进不出

未登记的缺口红,登记过的缺口绿但有名有姓。见
[`../infrastructure/declaration_data/core/known_gaps.yaml`](../infrastructure/declaration_data/core/known_gaps.yaml)。

## 怎么跑

```bash
python3 oc_app/domains/infra/assets/infra-ops/validate.py
python3 oc_app/domains/infra/assets/infra-ops/selftest_edges.py
python3 oc_app/domains/infra/assets/infra-ops/selftest_expectations.py
python3 oc_app/domains/infra/assets/infra-ops/selftest_procedures.py
python3 oc_app/domains/infra/assets/views/gen_system_view.py          # 重生成全景
python3 oc_app/domains/infra/assets/views/gen_system_view.py --check  # 守漂移
```

CI 见 `.github/workflows/infra-validate.yml`。**体检不在这里** —— 对照现实的探测只能在宿主跑，
入口是 [`ops/observe/doctor.py`](../../../../ops/observe/doctor.py)；它只消费本域声明，不反向拥有声明。
