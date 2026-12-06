# QuickShape for Krita · 停笔成型

Krita 停笔形状修正插件。自由绘画后保持笔尖停住，即可将笔画修整为规则形状，并保留当前笔刷的纹理、不透明度和压感变化。

**当前版本：1.2.0。已验证环境：Windows 64 位、Krita 5.3.4、Qt 5 / MinGW。**

## 效果演示

停笔成型、节点调整与双击圆心切换锚点（2 倍速，约 23 秒）。

https://github.com/user-attachments/assets/6aca30d6-1d1e-4f9c-94da-c61efdc967a7

## 下载与安装

从 [Releases 下载最新版](https://github.com/chg6602-hash/QuickShape-for-Krita/releases/latest)，选择 **`QuickShape-for-Krita-Install.zip`**。

1. 在 Krita 中打开 **工具 → 脚本 → 通过文件安装 Python 插件**，选择 ZIP，**无需解压**。有些中文版本将此命令译为“从文件导入 Python 插件”。已有旧版时允许覆盖。
2. 按提示启用 **停笔成型 · QuickShape for Krita**；没有启用提示时，在 **设置 → 配置 Krita → Python 插件管理器**中勾选它。
3. 保存画稿，完全退出并重新打开 Krita。
4. 从 **设置 → 停靠面板 → 停笔成型**打开面板，也可使用 **工具 → 脚本 → 停笔成型：识别设置**。

GitHub 自动提供的 **Source code** 压缩包用于查看和开发源码。安装插件请使用上面的安装包。覆盖旧版 Tingbi 时会保留原有识别设置。

## 使用

- 使用自由笔刷，在可见、未锁定的颜料图层上绘制。停住约 450 毫秒后自动成型，无需先抬笔。
- 成型后继续按住并拖动，可调整大小和方向；抬笔后可拖动节点，或在上方候选栏切换形状。鼠标和数位笔均可操作。
- 椭圆长、短轴的四个端点均可拖动，默认固定对侧端点。双击圆心（数位笔双点）切换为圆心锚点，再次双击取消；拖动圆心可移动整个图形。
- 接近横平竖直的矩形和正方形会自动吸附；明显倾斜的画法保留方向。
- 按 Tab 切换候选，Esc 取消修整；支持 Krita 原生撤销和重做。
- 面板提供识别形状勾选和灵敏度设置；取消全部形状即可暂停识别。候选栏选中项使用主题高亮色，与选中图层一致。

支持直线、圆弧、椭圆弧、平滑曲线、圆、椭圆、矩形、正方形、三角形、多边形和折线。“圆弧”勾选同时控制圆弧与椭圆弧。压力效果由当前笔刷决定。请关闭 Krita“累计撤销”。

## 1.2.0 更新

- 在成型中优化了操作逻辑和绘制效果。
- 增加了双击圆心切换锚点的功能。
- 修复了一些 bug。

## 反馈

遇到问题时，请通过 Issues 提供 Krita 版本、操作系统、使用的笔刷及复现步骤。

## 许可与来源

以 **GPL-3.0-or-later** 发布，见 [LICENSE](LICENSE)。早期开发参考了 [pandoradiscoverer/quick-shape-krita](https://github.com/pandoradiscoverer/quick-shape-krita)；模块来源与重写范围记录于 [源码来源说明](SOURCE-NOTES.zh-CN.txt)。内部包名保留为 `tingbi`，用于兼容已有安装与设置。

---

QuickShape for Krita is a hold-to-shape plugin. The Chinese name is 停笔成型. Download **QuickShape-for-Krita-Install.zip** from Releases and import it with Krita's Python plugin importer.
