# `mongolian/` — 传统蒙文 编码整形 + 竖排渲染(F 类·护城河)
- **类型**:MCP(自建,HarfBuzz/Pango + mongol_code;stdio→服务)
- **被哪个 role 用**:**mongolist**
- **场景举例**:① 校验文本整形是否正确(FVS/MVS);② 蒙文串→**竖排 PNG**(产品输出);③ Menksoft↔Unicode 互转;④ 编码回归黄金集对比(改文本/编码时 block)。
- **为什么 CC 不行**:CC 不能做 HarfBuzz/Pango 竖排整形与 FVS/MVS 变体选择。
- **状态**:⭐现在(护城河) · **成本**:自建免费(只算力)
> 总表 ../README.md;编码回归纪律见 mongolist SOUL / super-team-map §5。
