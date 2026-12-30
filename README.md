# 住宅量房到效果图 · home-design-flow

一个中文 Codex 技能。可以从量房手稿开始画 CAD、检查尺寸、搭建 Blender 白模，也能从已有户型图、现场照或效果图开始，单独处理某个环节。模型做好后，还能继续做全景看房网页和漫游视频。

## 安装到 Codex

把下面这句话发给 Codex 即可。

```text
请用 $skill-installer 安装 https://github.com/butterfly22422/home-design-flow/tree/main/home-design-flow
```

也可以下载 [仓库 ZIP](https://github.com/butterfly22422/home-design-flow/archive/refs/heads/main.zip)，解压后把含有 SKILL.md 的内层 `home-design-flow` 文件夹放到用户目录下的 `.agents/skills/`。已有同名技能时先备份，避免覆盖自己的修改。安装后开启新对话试用。

## 第一次试用

上传一张量房图，最好标出一条已知长度，然后发送以下请求。

> 使用 $home-design-flow 把这张手稿转成可编辑的 DXF 草稿。区分原始读数和推算尺寸，把需要复测的地方单独列出来。

有平面数据后，可以接着发这条请求。

> 沿用这版平面做 Blender 白模。在完成地面以上 1.2 米正对客厅主墙设置相机，给我白模图和可编辑模型。

如果只想局部调整，可以这样说。

> 保留这张客厅照片的机位、门窗和现有家具，只把地板换成浅橡木。先给我看改图范围和完整提示词。

## 按需配置环境

| 任务 | 所需环境 |
|---|---|
| 整理需求、编写提示词、接收酷家乐底图 | Codex，读图时需要图像理解能力 |
| 平面线稿与初版 DXF | Python 3.10 或更高版本，轻量脚本仅用标准库 |
| 尺寸校验、分层 DXF、平面预览 | 在技能目录运行 `python -B scripts/environment.py --install cad` |
| 三维白模与机位图 | 可执行 Blender，建议使用 4.5 LTS |
| 全景看房、漫游视频 | 带家具、材质和灯光的完整 Blender 模型，视频另需 ffmpeg 和 Python 的 OpenCV |
| 实际生成或修改效果图 | 当前会话需具备相应的图像工具 |

先检查系统、已有环境和应用。进入技能目录运行 `python -B scripts/environment.py` 查看可用环境，加 `--install cad` 或 `--install blender` 只补缺项。若缺少 Python 或包管理器，按[环境说明](home-design-flow/references/workflow.md)操作。Windows 用户可使用 py -3，Mac 用户可使用 python3。酷家乐由其他对话操作，这里接收已有底图。

## 从选片到精渲

先定设计范围。可以只还原，也可以授权完善或重新设计。主机位优先正面一点透视，斜向两点透视，立线垂直，完成面以上 1200 mm。镜头默认 32 mm，全画幅短于 28 mm 要先获得许可。先拍 640×400 的预览，核对主体裁切、遮挡、画边拉伸、重复机位。选定后从同一份模型只精渲指定机位。见[机位操作](home-design-flow/references/camera.md)。模型及机位记录变更后须重新选片。两次输出保留场景清单。外链贴图、复杂着色器、视觉遮挡和 AI 改图仍需逐图核实。

## 全景和漫游视频

> 使用 $home-design-flow 把这个 Blender 模型做成手机能点开的全景看房，带小平面图，能切白天和夜晚。

> 用定稿模型做一条一镜到底的漫游视频，先给我低清预览看走法。

这两部分只写经验，不规定做法。方案还在改时先做全景，定稿后再拍视频。[全景经验](home-design-flow/references/panorama.md)里有站位、出图和网页的省时办法，[视频经验](home-design-flow/references/video.md)里有防闪、少渲画面和路线检查。耗时数字来自一台 M4 Pro，换机器请先试渲。

## 持续添加风格

按[模板](home-design-flow/references/styles/添加风格.md)每个风格写一份 Markdown，放在项目的「风格库」或用户目录的 `.home-design-flow/styles` 下。指定风格或技能优先，也可自动匹配，同一底图可用同一技能多案或多技能比较，微调接上次结果。检查项目配方可运行 `python -B scripts/styles.py "原木" --project 项目路径`。公开仓库只包含通用文字配方，个人与公司资料保留在库外。

## 校验

从仓库根目录用带 CAD 依赖的解释器执行 `python -B -m unittest discover -s tests`。分段尺寸需同时绑定实际墙和口径，未绑定可先出草稿。非草稿须明确确认，版本摘要见[量房规则](home-design-flow/references/survey.md)。尺寸及输出仍需现场复核。

[技能入口](home-design-flow/SKILL.md) · [量房与平面](home-design-flow/references/survey.md) · [模型与交接](home-design-flow/references/model.md) · [全景经验](home-design-flow/references/panorama.md) · [视频经验](home-design-flow/references/video.md) · [来源及第三方许可](home-design-flow/references/sources.md)