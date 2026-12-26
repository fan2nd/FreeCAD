# F103 小蓝板底盒

STM32F103C8T6 Type-C 小蓝板用敞口底盒。两排针脚向下，PCB 两条长边落在四个承托框上。底板整面封闭。两条长边中间各有一个弹性卡扣，扣住 PCB 外缘防止脱出。

[FreeCAD 工程](models/F103小蓝板底盒.FCStd) · [底盒 STEP](models/底盒.step) · [打印 STL](print/底盒.stl) · [俯视图](previews/俯视.png) · [设计与验证](../../dhf/F103小蓝板底盒.md)

![底盒](previews/底盒.png)

## 放板与取板

1. 核对板子长宽和板底至最长针尖的距离。参考板为 53.34 × 22.86 mm，内腔 54 × 23.6 mm。板下可用高度 10 mm，需留出打印误差与焊接偏差。若板底到针尖已达 10 mm，请先增高承面。
2. [按图放入](previews/放入方向.png)，Type-C 对宽开口，SWD 对窄开口。将排针竖直放入，均匀按下 PCB 两侧的空白板边，沿导入斜面撑开扣头。检查板子四处落稳、两只扣头都已回弹到板边上方。若板子翘起，先检查排针歪斜、胶座高度和板底突出物，避免硬压。
3. [装板后](previews/落板.png)顶部敞开，插拔线缆时扶住板边。取板时按[卡扣截面](previews/卡扣截面.png)的箭头方向将两只扣头轻轻向外拨开，板边脱离扣头后从缺口平稳上提，避免撬动排针。预览仅显示 PCB 外形和排针，省略板上元件。

![卡扣截面](previews/卡扣截面.png)

参考 PCB 厚 1.6 mm，居中时两边各搭接 0.63 mm。试装先在软垫上方缓慢倒置检查，确认板子没有脱出。弹臂回弹、抗脱力和反复拆装寿命仍待试印验证。另见[承托和排针截面](previews/排针截面.png)。

## 打印与调整

只打印一件。外底面贴台，开口向上，首层和其余层均为 0.2 mm，0.4 mm 喷嘴，2 圈墙，关闭支撑。外形 56.4 × 26 × 15.2 mm，普通侧壁高 12.6 mm。底板和侧壁各 1.2 mm，承托筋 0.8 mm。

在主工程的「底盒参数」里编辑板长、板宽、板厚、板下净高。板厚和扣根余量控制卡扣起扣高度，扣头内伸量控制搭接量和双斜面高度。按 0.2 mm 整层调整净高，针尖净空等于板下净高减去实测伸出量。长宽变化会带动腔壁及承框，改动后需复核四角、板边搭接、接口与针脚净空，再选「底盒」重新导出。树中的「板与排针」仅作尺寸检查，默认隐藏。

在 FreeCAD 图形界面运行 [Build.FCMacro](scripts/Build.FCMacro) 会按 [Build.py](scripts/Build.py) 中的默认参数重建并覆盖主工程和导出文件。自定义尺寸请先另存至工程目录外。脚本执行默认尺寸回归，[CheckPrint.py](scripts/CheckPrint.py) 可单独用 Python 3 回读 STL。

## 尺寸来源

- [立创地阔星规格书](references/F103C8T6.pdf)第 2、3 页用于参考 Type-C、SWD 的方向、背面元器件区域和板长宽。[原始 PDF](https://atta.szlcsc.com/upload/public/pdf/source/20241206/D7467B743BEDB0C7B9E08FA0EBB7E773.pdf)
- [Handson Technology 小蓝板图纸](references/BluePill.pdf)第 3 页机械图的排距 15.24 mm 用作检查参考。上方机械图长宽 53.34 × 22.86 mm 与立创图相同，下方照片标注 53 × 22.5 mm。按 Type-C 版图纸确定内腔。[原始 PDF](https://handsontec.com/dataspecs/module/STM32F103%20module.pdf)
- [Same Sky SSK01-MPH-254](references/SSK01-MPH-254.pdf)第 2 页用于参考 1×20 直排针的胶座和插接段。按胶座贴板计算，2.54 + 6 = 8.54 mm。实际板型、针长、焊接高度与插头外壳未实测。[原始 PDF](https://www.sameskydevices.com/product/resource/ssk01-mph-254.pdf)
