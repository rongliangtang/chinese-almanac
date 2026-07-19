# Chinese Almanac Skill

`chinese-almanac` 是一个面向通用 AI agent 的中文万年历 / 黄历 skill，可适配 Claude Code、Codex、WorkBuddy、OpenClaw 等支持读取项目说明、执行脚本和引用本地资源的 agent。它用于查询并解释公历、农历、闰月、节气、干支、八字、黄历宜忌、彭祖百忌、吉凶方位等信息。

它不是一个只输出“今日黄历卡片”的单源工具，而是一个**带来源分层、交叉校验和宜忌冲突说明**的专业查询 skill。

## 适用场景

适合使用本 skill 的场景：

- 需要查询某个公历日期对应的农历日期、闰月、干支、节气。
- 需要按具体时间查询八字 / 四柱，并关注节气交接边界。
- 需要查询黄历宜忌，但希望知道每个结果来自哪个口径。
- 需要比较多个黄历来源的相同项和冲突项。
- 需要在回答中给出可核验的函数、接口、网页或古籍参考位置。

不太适合的场景：

- 只想要一个娱乐化的每日运势卡片。
- 不关心来源，只想要一个单一“宜/忌”结论。
- 希望把黄历结果当作医疗、法律、金融、安全等高风险决策依据。

## 与其他黄历 Skill 的区别

常见黄历或 fortune skill 往往采用单一库或单一网页，直接输出“宜”和“忌”。这种方式简单，但会隐藏一个关键问题：**宜忌没有统一的现代严格标准，不同口径之间可能直接冲突。**

本 skill 的差异是：

1. **严格字段和解释字段分层**
   - 公历输入、农历日期、闰月、节气、日干支、八字属于可严格校验或约定严格的字段。
   - 宜忌、黄道黑道、方位、彭祖百忌属于传统文化解释字段，需要标明口径。

2. **宜忌不做伪共识**
   - 输出共同宜、共同忌。
   - 输出两两来源相同项。
   - 输出直接冲突项，例如某事项在一个来源为“宜”，在另一个来源为“忌”。

3. **来源按可信层级标注**
   - 古籍权威支撑的程序实现。
   - 开源库实现口径。
   - 派生在线 JSON。
   - 普通公共网页旁证。

4. **联网数据可控**
   - 默认联网只尝试 HKO 和 Toolbox。
   - 普通公共黄历网页需要显式加 `--include-public-pages`，降低开源项目的合规和稳定性风险。

## 来源体系

### 严格日历层

严格日历层优先使用本地确定性引擎，避免靠语言模型手算：

| 来源 | 用途 |
| --- | --- |
| `lunar_python` | 八字 / 四柱、节气精确时刻、常见黄历字段。 |
| `sxtwl` | 农历日期、日干支、节气日的天文历法交叉校验。 |
| `cnlunar` | 1901-2100 范围内的 HKO 表口径交叉校验，并提供协纪风格宜忌。 |
| HKO Open Data | 联网时作为农历日期的官方开放数据参考。 |

### 宜忌多口径层

宜忌输出不会压成一个绝对结论，而是保留来源差异：

| Source key | 来源等级 | 说明 |
| --- | --- | --- |
| `cnlunar_xieji_style` | `classical_authority_backed_implementation` | 宜忌解释的优先权威参考。cnlunar 明确声明其每日宜忌规则来自《钦定协纪辨方书》卷九至卷十一的程序化翻译。 |
| `six_tail_common_almanac_table` | `implementation_reference_only` | 6tail/lunar-python 的通用老黄历表口径。适合代表常见开源万年历展示，但不标为权威。 |
| `online_toolbox_cnlunar_generated` | `derived_online_reference` | Toolbox 在线 JSON，元数据标明来源为 cnlunar，可作为结构化在线镜像参考。 |
| `online_public_huangli_pages` | `public_web_reference_only` | 普通公共黄历网页，仅作为联网旁证；除非页面明确披露底本或规则，否则不标权威。 |

## 宜忌权威参考

本 skill 对宜忌专业解释优先采用《钦定协纪辨方书》体系，尤其是：

- 卷十：宜忌
- 卷十一：用事
- 卷九至卷十一：cnlunar README 所声明翻译的规则范围

可核验参考：

- https://ctext.org/wiki.pl?if=gb&remap=gb&res=595276
- https://zh.wikisource.org/wiki/欽定協紀辨方書_(四庫全書本)/卷10
- https://zh.wikisource.org/wiki/欽定協紀辨方書_(四庫全書本)/卷11
- https://github.com/OPN48/cnlunar

注意：ctext、Wikisource、Google Books 等只是用于查证古籍信息和定位文本。开源项目不应批量下载、复制或再分发这些站点的大段内容。

## 安装

建议使用 Python 3.10+ 和独立虚拟环境：

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r scripts/requirements.txt
```

## 使用方式

基础查询：

```bash
python scripts/query_calendar.py --date 2026-07-19 --time 12:00
```

从其他工作目录调用时，请使用脚本和 `requirements.txt` 的绝对路径，不要假设 agent 的当前目录就是 skill 目录。

完全离线：

```bash
python scripts/query_calendar.py --date 2026-07-19 --time 12:00 --online-mode never
```

要求记录联网尝试，但 HKO 或 Toolbox 不覆盖时不直接失败：

```bash
python scripts/query_calendar.py --date 2026-07-19 --time 12:00 --online-mode required
```

额外抓取公共黄历网页作为旁证：

```bash
python scripts/query_calendar.py --date 2026-07-19 --time 12:00 --include-public-pages
```

公共网页抓取是 opt-in，因为普通网页通常没有稳定 API，也不一定提供明确开放数据许可。

## 验证

在独立环境中安装运行和测试依赖后，执行静态检查、skill 结构校验与回归测试：

```bash
python -m pip install -r scripts/requirements.txt -r tests/requirements.txt
ruff check scripts/query_calendar.py tests/test_query_calendar.py
pytest -q
python tests/validate_engine_matrix.py
python /path/to/skill-creator/scripts/quick_validate.py .
```

## 输出结构

脚本输出 JSON，主要字段为：

```text
input
recommended
output_layers.strictly_verifiable
output_layers.interpretive_multi_view.yiji
analysis
sources
```

宜忌重点查看：

```text
output_layers.interpretive_multi_view.yiji.source_policy
output_layers.interpretive_multi_view.yiji.reasoning_sources
output_layers.interpretive_multi_view.yiji.views
output_layers.interpretive_multi_view.yiji.comparison.same
output_layers.interpretive_multi_view.yiji.comparison.conflicts
```

在线严格字段的机器校验结果位于 `analysis.comparisons`。只有 `selected_lunar_vs_hko_lunar_date`、`selected_lunar_vs_toolbox_lunar_date` 等对应比较为 `true` 时，才应把在线来源描述为对本地结果的佐证。HKO API 的文档覆盖是 2023-01-01 至当前年份加两年的年末；HKO 另行发布的 1901-2100 对照表不等于 API 覆盖范围。

## 宜忌输出示例

示例说明格式：

```text
共同宜：祭祀、经络、补垣、塞穴
共同忌：无全来源一致项

冲突：安葬
- cnlunar/协纪风格：宜
  来源等级：classical_authority_backed_implementation
  来源依据：《钦定协纪辨方书》卷十“宜忌”、卷十一“用事”的程序化实现
- 6tail 通用老黄历表口径：忌
  来源等级：implementation_reference_only
  来源依据：lunar_python.Lunar.getDayJi()
- 公共黄历网页：忌
  来源等级：public_web_reference_only
  来源依据：具体网页 URL 和页面字段

结论：该事项存在口径冲突。若重视传统择日规则解释，优先看协纪口径；若关注大众万年历展示，则参考 6tail 和公共网页口径。
```

## 专业边界

- 八字依赖具体本地时间和流派约定。缺少时间或时区背景时，不应声称时柱可靠。
- 节气边界问题应使用精确节气时刻，而不是只看日期。
- HKO 曾提示未来部分新月或节气接近午夜时，换算结果可能出现一日差异；本 skill 对这些边界日期保留 warning。
- 宜忌属于传统文化解释系统，不是现代科学、法律或安全规则。

## 联网与合规说明

本 skill 可能引用或抓取以下外部来源：

- HKO / DATA.GOV.HK open data：使用时应标明数据来源，不暗示香港天文台或香港特区政府认可本项目。
- Toolbox Huangli JSON：作为 cnlunar 派生在线参考。
- ctext / Wikisource / Google Books：作为古籍定位和查证链接，不批量下载或再分发文本。
- 公共黄历网页：仅在 `--include-public-pages` 下抓取少量当日字段，作为旁证，不作为权威来源。

如果你把包含 HKO 数据的输出再发布，应标明来源为 Hong Kong Observatory / DATA.GOV.HK，并说明本项目不代表其认可或背书。

## 第三方依赖

依赖在 `scripts/requirements.txt` 中声明，本仓库不内置第三方源码：

| 依赖 | 许可证 |
| --- | --- |
| `lunar_python` | MIT License |
| `cnlunar` | MIT License |
| `sxtwl` | BSD License |

发布源码包时，建议在 release notes 或仓库说明中保留这些依赖的名称、版本范围和许可证信息。

## 许可证

本 skill 使用 MIT License 开源，见 `LICENSE`。

当前 `LICENSE` 中的版权持有人写为 `Liang`。如果仓库要用真实姓名、公司名或组织名，请在发布前替换。

## 免责声明

本项目提供历法计算和传统文化解释。黄历、宜忌、吉凶、方位、运势类输出仅供文化参考和娱乐，不应作为医疗、法律、金融、安全或其他高风险决策依据。
