# 量房与平面

## 看图到初稿

1. 在当前项目已授权资料中查看整张手稿，再放大疑读区。按楼层拆开，判断图纸上下、入口、柱网、墙端和开口顺序。多页从共同转角、门序和总尺寸拼合，不凭猜测镜像。分清俯视手绘与透视草图。
2. 先抄读数与测量口径。明确的本人更正优先，保留原读数。分别记外包、净距、墙中心距和实际量的墙面。总长减其余段可唯一算出缺段就记 calc 及算式。多解按清晰邻墙、比例和照片推定，记 estimated。两种读数冲突保留候选和差值，画一版并标 doubtful。无法确定单位写 unknown。不能因缺层高、窗台或家具尺寸阻止二维草稿。
3. 墙端小缝仅在方向、相邻墙、已知尺寸和洞口均支持时吸附到有限墙段。墙垛、自由端、已贴墙面和已确认端点不要硬接。移动起点后重算开口偏移，记录前后坐标。检查交叉、洞口和轮廓。自动修正最多两轮，仍有冲突就保留原读数，向用户交付可辨部分和标记。完全看不清时仅请求一张缺失区域照片。
4. 首轮直接交预览、可编辑的非施工 DXF 与简短说明，不等答题。推定、计算、疑读分开，正文只挑影响最大的 1–2 处。其余落入 plan.json 或核对记录。缺比例先画无单位轮廓，建议一条可用基准边；补尺寸后按相同测点距离求缩放比，检查横纵畸变，重算所有坐标、厚度和偏移，不拉伸原图凑数。用户反馈按编号只改关联几何，另存一版并列受影响机位。

## plan.json

UTF-8，平面 x 向右、y 向上。单位为 mm 或 unknown，未校准时用同一图上坐标单位。坐标为墙中心线，厚度正值。偏移从墙起点沿 start → end 量到洞口第一边，不能直接抄净墙边距。水平墙从左往右，左侧相交墙厚 200 时，左墙内皮起量 500 对应 offset 600。上边墙若从右往左，要从右侧折算。优先使用简短 ASCII 编号，文字说明单列。

```json
{
  "project":"Room A","units":"mm",
  "walls":[
    {"id":"A","start":[0,0],"end":[4200,0],"thickness":200,"exterior":true,"position_status":"read","thickness_status":"read"},
    {"id":"B","start":[4200,0],"end":[4200,3400],"thickness":200,"exterior":true,"position_status":"read","thickness_status":"read"},
    {"id":"C","start":[4200,3400],"end":[0,3400],"thickness":200,"exterior":true,"position_status":"read","thickness_status":"read"},
    {"id":"D","start":[0,3400],"end":[0,0],"thickness":200,"exterior":true,"position_status":"read","thickness_status":"read"}
  ],
  "openings":[{"id":"D1","wall":"A","type":"door","offset":600,"width":900,"offset_status":"calc","width_status":"read","note":"500 + 100"}],
  "rooms":[{"name":"Room","polygon":[[100,100],[4100,100],[4100,3300],[100,3300]]}],
  "measurements":[{"label":"X","type":"clear","walls":["B","D"],"value":4000,"status":"read"},{"label":"Y","type":"chain","basis":"clear","walls":["A","C"],"parts":[1100,2100],"value":3200,"status":"read"}],
  "issues":[]
}
```

- 每项来源选 read 清晰读数、confirmed 设计师已确认、calc 唯一推算、estimated 暂估、doubtful 存疑。注明页码、位置与推定依据。未证实的墙和洞口不要默认当 read。状态字段见样例。issues 各含 text 和 status，纯高度问题另加 scope 为 model。
- 门窗分别为 door、window、opening（无门洞口）。可选 sill 窗台标高、head 洞顶标高、height_status。门扇方向明确才给 swing，如 {"hinge":"start","side":1}，side 是沿墙左法向 1 或右法向 -1。墙的 free_end 仅用于已辨认的独立端。房间多边形沿内墙面逆时针。defaults 可给 wall_height、wall_height_status、door_head、window_sill、window_head、height_status。
- measurements 的 clear 核平行墙净距，overall 核外包，chain 核分段总和及关联墙间距，须给 walls 和 basis（clear 净距、overall 外包、center 中心距）。无关联只能出草稿。校验整段不代表各分段定位正确，关键分段各自绑定墙另验。房间边界按内皮，明确的开放区可给 open_plan 为 true。先运行检查，改图时删除两个确认字段，未确认不得代签。。保留原始凭据，不能只把已画好的坐标反算成“手稿读数”。

## 实际出图

宿主支持量房时先用原生工具。独立运行时，S 为当前 Skill 的 scripts 绝对路径，Plan 为当前版本 plan.json 的绝对路径。使用 Python 3.10+，Windows 示例中 py -3 可换成已有的 python 或虚拟环境解释器。新建版本文件夹并在里面执行，每个 --out 指向不存在的新子目录。绝不覆盖旧图。

1. 先用[轻量脚本](../scripts/draft.py)，只需 Python 标准库。执行下方第一行，打开 preview.svg 并核对墙、洞口、推定和单位。draft.dxf 是线段草稿，CL 表示中心距，独立 ESTIMATE 图层，非完整工程标注。错位或越界时复核坐标，仍无解可暂不画冲突洞口，保留原记录和遗漏清单，不能静默修短或移走。没有 Python 时尽量直接交可编辑 SVG 和结构数据，说明未出 DXF。
2. 有毫米依据和依赖时，继续运行[检查](../scripts/check_plan.py)及[详细出图](../scripts/plan_to_cad.py)，二者共用[几何库](../scripts/plan_lib.py)。缺依赖可用项目虚拟环境安装 [requirements](../scripts/requirements.txt)，不修改系统 Python。检查退出 1 为错误，修正前保留线稿。退出 2 为待核，可用 --draft 出详图。退出 0 仍需视觉核对。预览 PNG 来自 DXF 回读。转角外伸按半墙厚近似，异厚交接、斜墙、墙垛和非矩形外墙必须复核，不能把推定当现场实测。
3. 非草稿版必须有比例、有效测量、闭合核对、疑点解决且设计师明确确认该版本，才在副本标 designer_approved 为 true 并把该次检查 revision.txt 内容写入 approved_revision，去掉 --draft，另存新目录。任何修改撤销旧确认。回读 DXF 检查单位、图层、墙洞、标注和方向。图纸不代替现场复核或施工审定。

```powershell
py -3 -B "$S/draft.py" "$Plan" --out "01-draft"
py -3 -B "$S/check_plan.py" "$Plan" --cad --out "02-check"
py -3 -B "$S/plan_to_cad.py" "$Plan" --draft --out "03-detail"
```

已有 DXF 先查看单位、块变换、图层和已知尺寸，切勿直接将单线当作双墙。只做彩平时保留原 CAD，确认有平面几何再本地绘制。只给平面图片可按[二维规则](render.md)做展示副本。
