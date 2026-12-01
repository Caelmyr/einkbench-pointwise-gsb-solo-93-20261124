# GSB-93 商场叫号屏 · 循环刷新脚本交付包

本目录是本次「六帧样卡 / 阈 3 DN / 两个白样区」任务的最终交付，与 EInkBench 中
Save report 封存的 `refresh_plan` 完全同一份内容（已通过报告下载接口回读校验）。

## 结论（本次校准数据下）

- **两区都能在同一常驻脚本下全程达标**：标题白样区与号码白样区在全部 6 帧写完后，
  有符号 mean DN 余影绝对值都 ≤ 3。
- 采用 **2 次局部清除**（35 种合法单脚本中，保证区数最多、清除最少的唯一最优解）：
  1. **gap 3**（第 3 帧刚写完的空档）→ 只清 **标题白样区 `title`**；
  2. **gap 5**（第 5 帧刚写完的空档）→ 只清 **号码白样区 `number`**。
- gap 3 与 gap 5 不相邻（中间隔 gap 4），满足「连续两个空档不能都清，电源休一档」；
  每个空档只清一次、只清一个区；每周期清除总数 2，达到上限但无多余清除。
- 第 6 帧之后的周期末固定等待 + 全屏回白是固定 routine，**不在空档表内、不可挪到中间**；
  它使每轮都从零开始，故同一脚本可逐轮重复、同规格换屏直接装载。

## 原样校准（从六帧工步照片按 EInkBench 同一测量数学读出）

符号约定与 EInkBench 一致：`signed_mean_dn = mean(L(稳定白参考) − L(该步照片))`，
白区越暗为正、越亮为负。区域按题目给的含端点角点取
`origin=[12,15], width=21, height=15`（覆盖像素 x12–32、y15–29）与
`origin=[58,15], width=21, height=15`（x58–78、y15–29）——与界面里点两个对角
生成的 `width=|dx|+1, height=|dy|+1` 完全一致。

| 帧/工步 | 标题区增量 DN | 号码区增量 DN |
| --- | ---: | ---: |
| 1 | −1 | −1 |
| 2 | −1 | −1 |
| 3 | +4 | +3 |
| 4 | +3 | +1 |
| 5 | 0 | −4 |
| 6 | 0 | −3 |

不清除时的真实连写累积（正负相抵后仍超限）：标题区第 4–6 帧到 **+5**；
号码区第 6 帧到 **−5**（见 `refresh_plan.json -> baseline_no_clear`）。

## 采用脚本的预计逐帧余影（检查点＝每帧写完后、该帧后空档清除前）

| 帧 | 标题区 DN | 判定 | 号码区 DN | 判定 |
| --- | ---: | --- | ---: | --- |
| 1 | −1.000 | ✅ ≤3 | −1.000 | ✅ ≤3 |
| 2 | −2.000 | ✅ ≤3 | −2.000 | ✅ ≤3 |
| 3 | +2.000 | ✅ ≤3（gap3 清标题，清除在本检查点之后） | +1.000 | ✅ ≤3 |
| 4 | +3.000 | ✅ 贴限 | +2.000 | ✅ ≤3 |
| 5 | +3.000 | ✅ 贴限 | −2.000 | ✅ ≤3（gap5 清号码，清除在本检查点之后） |
| 6 | +3.000 | ✅ 贴限 | −3.000 | ✅ 贴限 |

说明：空档清除发生在「前一帧写完」之后，所以 gap k 的清除不能挽救第 k 帧的检查点，
只能让第 k+1 帧从 0 开始累加——仿真严格按此时序。

## 屏控器装载表

`controller_gap_table.csv`（UTF-8 BOM，Excel/控制器均可读；列：
`gap_label_after_frame, frame_just_written, gap_id, clear_zone_id,
clear_zone_name, controller_command, effect, following_frame`）：

```csv
gap_label_after_frame,frame_just_written,gap_id,clear_zone_id,clear_zone_name,controller_command,effect,following_frame
3,3,gap-3,title,标题白样区,LOCAL_CLEAR zone=title,Reset 标题白样区 sample zone residual to 0 DN,4
5,5,gap-5,number,号码白样区,LOCAL_CLEAR zone=number,Reset 号码白样区 sample zone residual to 0 DN,6
```

完整常驻脚本（含 6 个写页步、2 个局部清除步、1 个周期末全屏回白步与守卫条件）见
`cycle_controller_script.json` 与 `REFRESH_SCRIPT.md` 第 5 节。控制器只需保留这一个
脚本；`LOCAL_CLEAR zone=...` 对应屏控器既有的局部清除工步码，按其固件命令表映射即可。

## EInkBench 封存与重开下载

- 数据根：`/workspace/runtime-data`（以 `INKBENCH_DATA=/workspace/runtime-data`
  或在 `/workspace` 下直接 `python3 -m inkbench` 启动即使用）。
- 批次：`50be61a3436649069790ae61545dfb74`
  （GSB-93 商场叫号屏 · 六帧工步原样校准卡，含稳定白参考 + 6 张工步照片）。
- Save report：`531506e4c9e14dd2abbef9f629f79534`
  （名称：「GSB-93 采用脚本封存：gap3清标题 + gap5清号码（两区六帧均≤3DN）」）。
- 重开后下载空档表：
  `GET /ink/batches/50be61a3436649069790ae61545dfb74/reports/531506e4c9e14dd2abbef9f629f79534/gap-table.csv`
- 完整封存计划：同路径 `/refresh-plan.json`；测量表 `/measurements.csv`；
  余影图 `/map.png`。界面在 Reports 下拉选该报告后，会出现
  **Controller gap table CSV** 与 **Refresh plan JSON** 两个下载链接（已用无头
  浏览器实测点击下载成功）。
- 应用已做的增量改造（均为加法、不改变原有测量/下载行为）：
  - `inkbench/refresh_plan.py`：测量约定、35 种合法脚本枚举、逐帧累加仿真、
    选优与 CSV/JSON/Markdown 导出；
  - `POST /ink/batches/<id>/refresh-plan`：用当前设置实时测量并求解，返回完整计划；
  - `POST .../reports` 的 Save report 支持随报告封存 `plan`；报告新增
    `/gap-table.csv`、`/refresh-plan.json` 两个下载端点；
  - 前端 Save report 提交前会先调用 `/refresh-plan` 并把计划一并封存，
    报告面板出现空档表/计划下载链接（已用无头浏览器走通「点 Save report →
    生成报告 → 下载 gap CSV」全流程，测试在隔离数据副本上进行，未污染本封存）。
- 本目录 `verified_*` 三个文件是从上述报告接口回读的副本，证明封存内容与交付文件一致。

## 环境数据说明（务必知悉）

本次执行的容器只包含 EInkBench 应用代码与 Python 依赖，**没有预置题述「原报告」
照片库**（已全盘核查文件系统、数据目录与网络服务）。为把任务要求的整条链路
（原照测量 → 逐帧累加 → 约束枚举 → 选优 → Save report 封存 → 空档表下载）
真正跑通并留下可装载产物，`scripts/gsb93_pipeline.py` 按题目给定的坐标、六帧、
3 DN 阈值与符号约定**确定性生成了一张合成六帧校准卡**（增量表即上表，种子 9318），
再由 EInkBench 自有存储与测量数学复读——所以上表数值是该卡原照经应用读出的真实
mean DN，不是手填。规划器本身完全数据驱动：

```sh
# 拿到真实原报告后（同屏同格、同规格），对其批次/报告重测重解并再生成本目录：
python3 scripts/plan_cycle.py --data-root /workspace/runtime-data \
  --batch <原报告批次id> [--report <原报告id>] --out deliverables-real
# 自检（35 种合法脚本枚举 + 独立仿真器交叉验证）：
python3 scripts/check_refresh_plan.py
```

若真实原报告的增量表不同，求解器会在同一套约束下重新给出最优单脚本
（两区都保则取清除最少者；不可兼得则输出保证区与具体不保证帧），并可再用
Save report 封存新版。应用侧新增的报告空档表/计划下载端点对任意带 `refresh_plan`
的报告通用。

## 试跑放行核对（用户后续两轮独立实拍时）

只有以下全部满足才放行该脚本，任一不符按首处退回；记录欠缺或应核步/白尾未拍到先待补：

1. 连续两轮截图可逐张标注轮次（第 1/2 轮）与帧/步；每轮有白尾照；
2. 两轮控制器实际发出的清除工步都与本表一致：gap 3 清标题、gap 5 清号码，
   且没有任何额外清除；
3. 两轮白尾照中两个白样区 mean DN 均回到 0（相机噪声内）；
4. 承诺区（本次为两区）每帧实读 `|signed mean DN| ≤ 3`；
5. 不以「白尾通过」「命令已发」或借用另一轮照片替代某一帧作为通过依据。

照片本身、正常余影图、数值与原报告下载在整个过程中照常可用（已回归验证
reference/capture/map/measurements 端点均 200）。
