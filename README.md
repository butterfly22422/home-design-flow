# 住宅量房到效果图 · home-design-flow

一个中文 Codex 技能。可以从量房手稿开始画 CAD、检查尺寸、搭建 Blender 白模，也能从已有户型图、现场照或效果图开始，单独处理某个环节。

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
| 整理需求、编写提示词、准备酷家乐交接任务 | Codex，读图时需要图像理解能力 |
| 平面线稿与初版 DXF | Python 3.10 或更高版本，轻量脚本仅用标准库 |
| 尺寸校验、分层 DXF、平面预览 | 在技能目录里用虚拟环境运行 `python -m pip install -r scripts/requirements.txt` |
| 三维白模与机位图 | 可执行 Blender，建议使用 4.5 LTS |
| 实际生成或修改效果图 | 当前会话需具备相应的图像工具 |

技能原文保留了作者的 Windows 环境示例。其他电脑无需创建相同盘符。可以告诉 Codex “请先定位本机 Python 和 Blender，按实际路径运行，缺少依赖时先说明”。安装技能本身不会安装这些软件。

酷家乐部分提供建模和交接流程。直接操作网页需要另有浏览器控制能力和用户本人的登录状态。图纸识别结果请结合实测尺寸复核。

[技能入口](home-design-flow/SKILL.md) · [量房与平面](home-design-flow/references/survey.md) · [模型与交接](home-design-flow/references/model.md) · [来源及第三方许可](home-design-flow/references/sources.md)