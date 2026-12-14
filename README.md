# QuickShape for Krita · 停笔成型

Krita 停笔形状修正插件。自由绘画后保持笔尖停住，即可将笔画修整为规则形状，并保留当前笔刷的纹理、不透明度和压感变化。

**当前源码版本 1.3.1** · Windows 64 位 · Krita 5.3.5 · Qt 5 / MinGW

## 效果演示

停笔成型、节点调整与双击圆心切换锚点（2 倍速）。

https://github.com/user-attachments/assets/6aca30d6-1d1e-4f9c-94da-c61efdc967a7

## 下载与安装

从 [Releases 下载已发布的安装包](https://github.com/chg6602-hash/QuickShape-for-Krita/releases/latest)，选择 **`QuickShape-for-Krita-Install.zip`**。如需从当前分支构建，请在仓库根目录运行 `python tools/build.py --output dist`，安装包将生成在 `dist/` 目录中。

1. 在 Krita 中打开 **工具 → 脚本 → 通过文件安装 Python 插件**，选择 ZIP，**无需解压**。有些中文版本将此命令译为“从文件导入 Python 插件”。已有旧版时允许覆盖。
2. 按提示启用 **停笔成型 · QuickShape for Krita**；没有启用提示时，在 **设置 → 配置 Krita → Python 插件管理器**中勾选它。
3. 保存画稿，完全退出并重新打开 Krita。
4. 从 **设置 → 停靠面板 → 停笔成型**打开面板，也可使用 **工具 → 脚本 → 停笔成型：识别设置**。

GitHub 自动提供的 **Source code** 压缩包用于查看和开发源码。安装插件请使用上面的安装包。覆盖旧版 Tingbi 时会保留原有识别设置。

## 使用

- 使用自由笔刷，在可见、未锁定的颜料图层上绘制。全新安装默认停住 450 毫秒后自动成型，无需先抬笔。
- 成型后继续按住并拖动，可调整大小和方向；抬笔后可拖动节点，或在上方候选栏切换形状。鼠标和数位笔均可操作。
- 椭圆长、短轴的四个端点均可拖动，默认固定对侧端点。双击圆或椭圆圆心切换固定点。再次双击切回对侧端点，拖动圆心可移动整个图形。
- 接近横平竖直的矩形和正方形会自动吸附；明显倾斜的画法保留方向。
- 按 Tab 切换候选，Esc 取消修整；支持 Krita 原生撤销和重做。
- 在面板顶部开关识别，勾选要识别的形状。可输入停笔毫秒数或拖动滑块。候选栏选中项使用主题高亮色，与选中图层一致。

支持直线、圆弧、椭圆弧、平滑曲线、圆、椭圆、矩形、正方形、三角形、多边形和折线。“圆弧”勾选同时控制圆弧与椭圆弧。压力效果由当前笔刷决定。请关闭 Krita“累计撤销”。

## 1.3.1 更新

- 增加「启用停笔成型」开关，暂停识别时保留已选形状。
- 停笔识别时间可独立调节，范围为 100–3000 毫秒。灵敏度仅控制形状容差。
- 插件自动匹配系统显示语言，支持简体中文、繁体中文、英语、日语、韩语、德语、法语、西班牙语、葡萄牙语和俄语。未匹配时使用英语。
- 面板增加「双击圆或椭圆圆心切换固定点」提示。
- 修复使用 Ink brush 25 等带速度响应的笔刷时，成型后椭圆只剩短弧的问题。

## 反馈

遇到问题时，请通过 Issues 提供 Krita 版本、操作系统、使用的笔刷及复现步骤。

## 许可与来源

以 **GPL-3.0-or-later** 发布，见 [LICENSE](LICENSE)。早期开发参考了 [pandoradiscoverer/quick-shape-krita](https://github.com/pandoradiscoverer/quick-shape-krita)；模块来源与重写范围记录于 [源码来源说明](SOURCE-NOTES.zh-CN.txt)。内部包名保留为 `tingbi`，用于兼容已有安装与设置。

---

QuickShape for Krita is a hold-to-shape plugin. The Chinese name is 停笔成型. Download **QuickShape-for-Krita-Install.zip** from Releases and import it with Krita's Python plugin importer.


The panel follows the system display language. Set the hold time independently of sensitivity. Double-click the center of a circle or ellipse to switch the anchor point.
