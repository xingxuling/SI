# SI v0.1 · 生成、反演与验证计算规则

SI 在 RL E13 的执行链上生成、运行和重建计算结构。当前切片包括可变的表层构造、有限关系正逆运算、留出任务上的机制反演、图灵机转移规则生成和局部编译器自举。保留了 RL E3 的 G1–G3 谱系，以及 E13、E7、E6、E5、Stage 3 的兼容见证。

## 快速开始

使用 CPython 3.11，从源码运行一个递归加法示例。

```console
git clone https://github.com/xingxuling/SI.git
cd SI
python -B -m si run examples/demo.si --args-file examples/demo-args.json
```

[示例程序](examples/demo.si) · [进入 REPL](#运行) · [融合机制](FUSION.md) · [实验边界](ENGINEERING.md)

## AI 实验与三语言融合

SI 生成测量策略，RL E13 编译执行规则，RCL 原生虚拟机运行决策函数。Python 负责编排、链接、模拟观测和独立参考核验。三者共享有限决策表，当前语法和接口仍处于实验阶段。

第 50 代在 54 个已知合成机制上实现逐个辨识，平均测量 4.96 次，最多 6 次。固定测量集合需 9 次才能区分全部候选。这个结果衡量给定候选库内的测量次数。 [融合原理和复验](FUSION.md)

后续实验用一个标注的星形图及其节点置换学习复核规则。在原有 54 个机制上，两种复核模式均保留正确识别。另取 19 个未参与学习的四节点连通图，比较系统遇到陌生输入时的行为。

| 策略 | 已知机制平均测量次数 | 陌生图误判 | 陌生图返回未知 |
| --- | ---: | ---: | ---: |
| 原策略 | 4.96 | 17 | 2 |
| 单次复核 | 5.74 | 9 | 10 |
| 完整复核 | 10 | 0 | 19 |

星形图的四种标号均包含在置换扩增中。这组实验只覆盖精确合成读数，完整复核的结果限于本次测试集。 [训练规则](examples/ai-review.si) · [复核数据](evidence/ai-review/report.json)

先完成下方核心环境配置。仓库包含已生成的策略与回执，可直接运行 `python -B fusion_check.py` 离线核对。复跑融合与 AI 实验还需同级 [RCL 工程](https://github.com/xingxuling/RCL)（目录名 `RCL-development-20261118`），或将 `SI_RCL_DIR` 指向含 `native/rclc.exe`、`native/rclvm.exe`、`selfhost/compiler.rbc` 的兼容 Windows 工程。按顺序运行以下命令可重新生成依赖工件。

```powershell
python -B evolve15.py
python -B fusion.py
python -B fusion_check.py
python -B ai_review.py
```

## 运行

已复验环境为 Windows、CPython 3.11.6。核心无需安装第三方依赖。仓库已包含 runtime 目录中的 RL E13 基座。从仓库根目录运行。可用环境变量 `SI_RL_DIR` 指定另一份相同的 RL 基线。

```powershell
python -B -m si surface
python -B -m si compile examples/demo.si --out demo-image.json
python -B -m si run demo-image.json --args-file examples/demo-args.json
python -B -m si machine examples/unary-turing.json --steps 10
python -B -m si rcl-export examples/demo.si --entry join-r --args-file examples/relation-input.json
python -B acceptance.py
```

示例计算一加二，并返回可作为数据传递的结构。机器命令读取声明式转移表，调用 SI 工厂生成可执行规则，再按需运行。RCL 导出命令返回关系端点、内容摘要和 RCL 源码。

```powershell
python -B -m si repl examples/demo.si
```

```text
:surface
(点 (world (machine root) time))
:circle 3 (圆 toggle on)
(接 (cons (edge a b) nil) (cons (edge b c) nil))
:evolve examples/extension.si derive-extension ["验","classify-new","accepted","refused"]
(验 (ok sample))
:rollback
:quit
```

程序新增的「验」构造会执行生成的分类规则。回滚恢复父版本和父版本对该表达的解释。源文件用可替换的 S 表达式承载，示例语法属于本轮候选。

根、元、阶三类方程可用 `python -B equation_cycle.py` 复验。循环收缩候选机制、重跑到稳定点，并生成可装载的预测工件。 [方程循环与有限最小性](EQUATION-CYCLE.md)

用 `python -B four_equations.py` 复验线性代数、图论、弦论与最小完备性四类方程的联合循环。 [四类方程与闭弦近似](FOUR-EQUATIONS.md)

用 `python -B wave_inversion.py` 从留出的合成波形反演图、边界和传播系数，生成独立镜像并回跑。 [波形反演与换拓扑消融](WAVE-INVERSION.md)

## 复验与范围

- `python -B acceptance.py` 离线回放 E1–E8，刷新 [验收记录](evidence/acceptance.json) 与生成工件。
- `python -B dwac_si.py` 使用本机独立 DWAC 和项目 TaoX 原包。可传 `--dwac-source` 和 `--taox-zip` 指向经摘要校验的原件。发行包含本轮真实运行回执。
- `python -B donor_probe.py` 用本机 PMC 和 RGM 源重跑可选接入。可传 `--pmc-compiler` 和 `--rgm-package`。原生 RCL 的已观测结果位于 `evidence/`。

[数学来源与候选语义](MATH.md) · [工程规格、实验边界和接入回执](ENGINEERING.md)
