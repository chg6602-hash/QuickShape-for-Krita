QuickShape for Krita · 停笔成型 1.2.0

安装：
1. 在 Krita 中打开“工具 → 脚本 → 从文件导入 Python 插件”，选择 QuickShape-for-Krita-Install.zip，无需解压。
2. 已有旧版时允许覆盖，并启用“停笔成型 · QuickShape for Krita”。同时停用其他同类形状修正插件。
3. 保存画稿，完全退出并重新打开 Krita。
4. 从“设置 → 停靠面板 → 停笔成型”或“工具 → 脚本 → 停笔成型：识别设置”打开设置。

使用自由笔刷和可见、未锁定的颜料图层。笔尖或鼠标保持按下，停住片刻即可成型，继续拖动可调整大小和方向。
抬笔后拖动节点调整，或点击上方候选栏切换形状。椭圆默认固定对侧端点，双击圆心（数位笔双点）切换圆心锚点，再次双击取消。
Tab 切换候选，Esc 取消修整。支持撤销/重做。面板可勾选识别形状和调整灵敏度；取消全部形状可暂停。
请关闭 Krita“累计撤销”。压力效果由当前笔刷决定。已验证 Windows 64 位 Krita 5.3.4（Qt 5 / MinGW）。
覆盖旧版 Tingbi 后保留已有设置。内部包名 tingbi 不变，无需手动移动插件文件。

1.2.0 更新：
- 在成型中优化了操作逻辑和绘制效果。
- 增加了双击圆心切换锚点的功能。
- 修复了一些 bug。

开发：python -m unittest discover -s tests -v
打包：python tools/build.py --output <输出目录>
许可证：GPL-3.0-or-later，见 LICENSE。来源记录见 SOURCE-NOTES.zh-CN.txt。
