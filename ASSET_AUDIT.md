# 游戏素材与衍生表审查清单（供公开发布前终审）

生成时间：2026-12-27 15:25:14 PST
底座版本：`hud139next`

## 1. 已从公开包彻底剔除的游戏方素材（0 分发）
| 资产 | 处理方式 |
|---|---|
| `ui/img/*.png`（精灵头像图片） | **已剔除**。`Advisor.cs` 已原生支持无头像时优雅降级显示精灵名标签。 |
| `seer_unity.sqlite`（官方配置库） | **已剔除**。提供 `scripts/setup_data.py` 由用户在本地自行从社区镜像或自有游戏目录生成。 |
| `pvpBan.json`（巅峰限制名单） | **已剔除**。同上，由 `scripts/setup_data.py` 在本地生成。 |
| 第三方 Fight Lab 权重与源码 (`fightlab.py` 等) | **已彻底剔除**（自动化文本+二进制扫描 0 命中）。 |
| 真实对局录像、日志、账号/米米号、内网地址/脚本 | **已彻底剔除**（自动化文本+二进制扫描 0 命中）。 |

## 2. 仍随包保留的轻量化辅助查找表（需维护者/Tony 确认）
以下 6 个文件为小窗文案翻译与面板推断所用的精简派生表（不含图片与完整官方库），若希望做到“100% 零游戏名称/描述随包”，可在下一版改为在 `setup_data.py` 中从用户本地 `seer_unity.sqlite` 动态生成：

| 文件路径 | 体积 | 用途与内容性质 |
|---|---:|---|
| `engine/marks.json` | ~2.0 MB | 刻印六维数值与名称映射（用于己方刻印面板反推 `lookup123.py`） |
| `engine/index123.json` | ~506 KB | 刻印 HP 档位数值索引（纯数字 ID 索引，无中文描述） |
| `engine/panel-params.json` | ~193 KB | 性格/种族/套装基础数值表（纯数字参数，无中文描述） |
| `engine/tables/buffs.csv` | ~278 KB | 战斗效果 ID → 中文简述模板（用于小窗状态栏中文说明） |
| `engine/tables/marks.csv` | ~130 KB | 精灵印记 ID → 中文说明（用于小窗印记提示） |
| `engine/tables/status.csv` | ~6 KB | 异常状态与能力等级名称映射 |
| `app/SeerAssistant.exe` 内嵌资源 `Names` | ~118 KB | 精灵 ID → 中文名称映射（用于无头像时的文字降级显示） |

## 3. 二进制字符串复查说明
对 `app/SeerAssistant.exe`、`net/Recorder.exe` 及全部 5 个 `build/*.so` 做了 ASCII + UTF-16LE 全量扫描：
- 零个人用户名、零本机路径、零 `.pdb` 调试路径、零内网地址/远程连接/代理配置、零外部第三方模型字符串。
- 仅存两处历史默认回退路径常量（`SeerAssistant.exe` 中的 `C:\SeerAI\game\Seer.exe` 仅在常规 `SeerLauncher` 路径不存在时回退；`Recorder.exe` 中的 `C:\SeerAI\advisor\logs` 在运行时被 `Host.cs --logs` 覆盖），不含任何个人信息。
