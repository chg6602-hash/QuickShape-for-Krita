# 停笔成形 · Tingbi

Krita 停笔形状修正插件。自由绘画后保持笔尖停住，出现预览再抬笔，即可将笔画修正为规则形状，并保留当前笔刷的压感变化。

**当前版本：1.0.2。已验证环境：Windows 64 位、Krita 5.3.4、Qt 5 / MinGW。**

## 下载与安装

从 [Releases 下载最新版](https://github.com/chg6602-hash/tingbi-krita/releases/latest)，选择 **`Tingbi-Krita-Install.zip`**。

1. 如果安装过 QuickShape，先在 Python 插件管理器中停用旧插件，避免重复处理笔画。
2. 在 Krita 中打开 **工具 → 脚本 → 通过文件安装 Python 插件**，选择 ZIP，**无需解压**。有些中文版本将此命令译为“从文件导入 Python 插件”。
3. 按提示启用 **停笔成形 · Tingbi**；没有启用提示时，在 **设置 → 配置 Krita → Python 插件管理器**中勾选它。
4. 保存画稿，完全退出并重新打开 Krita。
5. 从 **设置 → 停靠面板 → 停笔成形**打开面板，也可使用 **工具 → 脚本 → 停笔成形：识别设置**。

GitHub 自动提供的 **Source code** 压缩包用于查看和开发源码。通过 Krita 安装时请使用上面的插件安装包。

## 使用

- 使用自由笔刷，在可见、未锁定的颜料图层上绘制。
- 画完后保持笔尖接触画布并停住，出现预览后抬笔确认。默认灵敏度下约等待 450 毫秒。
- 预览期间按 **Tab** 切换候选，按 **Esc** 取消修正；继续明显移动可恢复自由绘画。
- 修正后，可在候选栏切换形状，或拖动节点调整。开始下一笔或按 Esc 结束编辑。
- 设置面板只有**形状勾选**和**灵敏度**。取消全部形状即可暂停识别。

识别形状包括直线、圆弧、椭圆弧、平滑曲线、圆、椭圆、矩形、正方形、三角形、多边形和折线。“圆弧”勾选同时控制圆弧与椭圆弧。

## 弧线识别

1.0.2 增加椭圆弧模型，并约束端点、弯曲深度和端部走向。扁平 U 形不再强制修成圆弧；标准圆弧仍优先识别为圆弧。

![弧线识别前后对比](docs/arc-comparison.png)

图中轮廓是按使用者示意图人工构建的回归样例。红点表示原始端点，灰色虚线表示样例轮廓，蓝色表示拟合结果；图示数值不代表所有笔画的误差保证。

## 压感与撤销

修正使用一条连续的原生笔画，避免分段接头重复叠加不透明度。粗细、不透明度等效果取决于当前笔刷是否启用了对应压力曲线。圆、椭圆及弧线采用浮点解析采样；修正和节点编辑保留整笔撤销。

使用前请关闭 Krita 的**累计撤销**。“原始轨迹”会按采集路径与压力重新绘制，纹理不保证与原笔画逐像素一致。

## 兼容范围

| 项目 | 范围 |
| --- | --- |
| 已验证平台 | Windows 64 位，Krita 5.3.4，Qt 5 / MinGW |
| 其他系统或构建 | 连续笔刷桥接依赖该构建的原生导出接口，尚未验证；接口缺失时保留原笔画 |
| 支持输入 | 鼠标、数位笔；真实数位板已完成连续绘画验证 |
| 压力效果 | 保留沿笔画的压力变化；倾斜、旋转、速度、随机纹理等不作逐笔复现保证 |
| 绘制资源限制 | 输入最多 2048 点，重绘最多 4096 点；笔刷尺寸上限 1024 像素，修正包围范围上限约 800 万像素 |

界面使用 Krita 停靠面板与原生 Qt 控件；自绘区域从当前主题调色板取色。

## 开发与验证

运行离线测试，仅需 Python 3：

```console
python -m unittest discover -s tests -v
```

构建可导入的插件安装包：

```console
python tools/build.py --output dist
```

构建脚本编译检查所有模块并运行测试；检测到本机 Krita 导入器时，会在临时目录验证首次与覆盖安装。源码由 Krita 自带 Python 加载，不需要编译 Krita 或另外分发 DLL。

1.0.2 已通过 **38 项离线测试和 39 项独立 Krita Script Runner / Qt 检查**。本次保留了 1.0.1 中已经过真实数位板验证的输入处理模块，详见 [验证说明](VALIDATION.zh-CN.txt) 和 [检查记录](validation/arc-checks.json)。

## 反馈

遇到问题时，请通过 Issues 提供 Krita 版本、操作系统、使用的笔刷、复现步骤，以及问题发生在普通绘画还是停笔成形之后。

## 许可与来源

以 **GPL-3.0-or-later** 发布，见 [LICENSE](LICENSE)。早期开发参考了 [QuickShape for Krita](https://github.com/pandoradiscoverer/quick-shape-krita)；当前 `tingbi` 包的模块来源与重写范围记录于 [源码来源说明](SOURCE-NOTES.zh-CN.txt)。

---

Tingbi is a hold-to-shape plugin for Krita. The UI and documentation are primarily in Chinese. The verified build is Windows x64 Krita 5.3.4 (Qt 5 / MinGW). Download **Tingbi-Krita-Install.zip** from Releases and import it with Krita's Python plugin importer.
