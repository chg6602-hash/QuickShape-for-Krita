# 停笔成形 · Tingbi

Krita 停笔形状修正插件。自由绘画后保持笔尖停住，出现预览再抬笔，即可将笔画修正为规则形状(包括圆，椭圆，直线，折线等)，并保留当前笔刷的压感变化。

**当前版本：1.0.2。已验证环境：Windows 64 位、Krita 5.3.4、Qt 5 / MinGW。**

## 效果演示

停笔修正、压感变化与节点调整的实际操作演示（约 27 秒）。

https://github.com/user-attachments/assets/0c4c3321-7ce8-4cac-84d4-118fe66cab74

## 下载与安装

从 [Releases 下载最新版](https://github.com/chg6602-hash/tingbi-krita/releases/latest)，选择 **`Tingbi-Krita-Install.zip`**。

1. 在 Krita 中打开 **工具 → 脚本 → 通过文件安装 Python 插件**，选择 ZIP，**无需解压**。有些中文版本将此命令译为“从文件导入 Python 插件”。
2. 按提示启用 **停笔成形 · Tingbi**；没有启用提示时，在 **设置 → 配置 Krita → Python 插件管理器**中勾选它。
3. 保存画稿，完全退出并重新打开 Krita。
4. 从 **设置 → 停靠面板 → 停笔成形**打开面板，也可使用 **工具 → 脚本 → 停笔成形：识别设置**。

GitHub 自动提供的 **Source code** 压缩包用于查看和开发源码。通过 Krita 安装时请使用上面的插件安装包。

## 使用

- 使用自由笔刷，在可见、未锁定的颜料图层上绘制。
- 画完后保持笔尖接触画布并停住，出现预览后抬笔确认。默认灵敏度下约等待 450 毫秒。

识别形状包括直线、圆弧、椭圆弧、平滑曲线、圆、椭圆、矩形、正方形、三角形、多边形和折线。“圆弧”勾选同时控制圆弧与椭圆弧。

## 兼容范围

| 项目 | 范围 |
| --- | --- |
| 已验证平台 | Windows 64 位，Krita 5.3.4，Qt 5 / MinGW |

界面使用 Krita 停靠面板与原生 Qt 控件；自绘区域从当前主题调色板取色。

## 反馈

遇到问题时，请通过 Issues 提供 Krita 版本、操作系统、使用的笔刷、复现步骤，以及问题发生在普通绘画还是停笔成形之后。

## 许可与来源

以 **GPL-3.0-or-later** 发布，见 [LICENSE](LICENSE)。早期开发参考了 [QuickShape for Krita](https://github.com/pandoradiscoverer/quick-shape-krita)；当前 `tingbi` 包的模块来源与重写范围记录于 [源码来源说明](SOURCE-NOTES.zh-CN.txt)。

---

Tingbi is a hold-to-shape plugin for Krita. The UI and documentation are primarily in Chinese. The verified build is Windows x64 Krita 5.3.4 (Qt 5 / MinGW). Download **Tingbi-Krita-Install.zip** from Releases and import it with Krita's Python plugin importer.
