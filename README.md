# SI v0.1 · 生成、反演与验证计算规则

SI 在 RL E13 的执行链上生成、运行和重建计算结构。当前切片包括可变的表层构造、有限关系正逆运算、留出任务上的机制反演、图灵机转移规则生成和局部编译器自举。保留了 RL E3 的 G1–G3 谱系，以及 E13、E7、E6、E5、Stage 3 的兼容见证。

[后续开发与验收计划](docs/DEVELOPMENT.md) · [技术架构与复验手册](docs/TECHNICAL.md)

## 快速开始

使用 CPython 3.11，从源码运行一个递归加法示例。

```console
git clone https://github.com/xingxuling/SI.git
cd SI
python -B -m si run examples/demo.si --args-file examples/demo-args.json
```

[示例程序](examples/demo.si) · [进入 REPL](#运行) · [融合机制](FUSION.md) · [实验边界](ENGINEERING.md)

## A26 根据复用收益更新保留规则

SI 在会话中按命中收益和无效淘汰调整 24 类结果的保护程度。五轮中，学习组的重复 P99 均高于关闭更新组。学习与回退已验证，未通过稳定提速验收，继续保留可选入口。

[使用与复验](docs/TECHNICAL.md#a26-根据复用收益更新保留规则) · [主报告](evidence/online/a26/report.json) · [敏感性分析](evidence/online/a26/sensitivity.json) · [DWAC 回执](evidence/online/a26/dwac.json)

## A25 压缩、保留、淘汰与重算

SI 根据重算成本、大小和空间压力选择存储方式。六轮汇总的重复 P99 降至 70.30 毫秒，但仅一轮胜过 A24 压缩候选，未通过稳定性验收。同预算交叉对照显示压缩缩短了重复任务总时间，SI 评分未显示独立提速。A25 仍为可选实验。

[使用与复验](docs/TECHNICAL.md#a25-压缩保留淘汰与重算) · [主报告](evidence/online/a25/report.json) · [敏感性分析](evidence/online/a25/sensitivity.json) · [DWAC 回执](evidence/online/a25/dwac.json)

## A24 结果保留与淘汰

SI 按重算成本、复用次数和计费空间决定去留。主实验结束时缓存对象明显缩小，进程峰值接近，重复 P99 未稳定降低。另一组任务的压缩候选在五组复杂重复请求中均降低 P99，尚待主集规格复验。保留 A23 路径。

[使用与复验](docs/TECHNICAL.md#a24-结果保留与淘汰) · [主报告](evidence/online/a24/report.json) · [压缩对照](evidence/online/a24/storage.json) · [DWAC 回执](evidence/online/a24/dwac.json)

## A23 多次调用与尾延迟

同一装载环境内复用相同的 SI 子计算，保留原始预算。840 条多次调用热请求的 P99 从 64.11 降至 47.44 毫秒，5 个进程都改善。单看重复遍仅 3 个进程改善，冷启动总耗时增加 1.25%。保留可选入口。

[使用与复验](docs/TECHNICAL.md#a23-多次调用与尾延迟) · [主报告](evidence/online/a23/report.json) · [DWAC 回执](evidence/online/a23/dwac.json)

## A22 首次绑定与调用路径复用

规划器和求值器各在首次调用时绑定一次，后续复用已验证的指令表。5 个独立进程的纯热总耗时和 P95 均下降，汇总分别下降 34.55% 和 34.77%。纯热 P99 仅 4 个进程改善，冷启动和短会话 P99 上升。保留可选入口。

[使用与复验](docs/TECHNICAL.md#a22-首次绑定与调用路径复用) · [主报告](evidence/online/a22/report.json) · [DWAC 回执](evidence/online/a22/dwac.json)

## A21 按需初始化 RL-E13

复用 A20 工件，第一次执行才装载已核验的 E9 字节码。同一会话的规划器与求值器共用执行基座。100 对新进程中，首次响应累计耗时下降 65.23%，8 请求会话累计下降 61.44%。纯热请求未稳定提速，保留可选入口。

[使用与复验](docs/TECHNICAL.md#a21-按需初始化-rl-e13) · [主报告](evidence/online/a21/report.json) · [DWAC 回执](evidence/online/a21/dwac.json)

## A20 预生成工件与直接装载

SI 可保存两份执行镜像和预生成规则，凭可信构建摘要直接装载。工件失效时回退 A19。100 对新进程计入一次生成后，首个响应累计耗时下降 70.06%，8 请求短会话累计下降 68.15%。从零生成只跑一次更慢，预热后 P99 未改善。保留可选入口。

[使用与复验](docs/TECHNICAL.md#a20-预生成工件与直接装载) · [主报告](evidence/online/a20/report.json) · [DWAC 回执](evidence/online/a20/dwac.json)

## A19 首次排名与冷启动

首次排名现在可以直接使用 SI 预生成的比较规则。对比 A18，热运行总耗时下降 49.4%，P95 下降 44.4%，P99 下降 33.7%，三个独立进程均改善。每次新建进程时，100 次冷启动累计耗时增加 3.2%，未见整体提速。逐步决策、预算和续算核验通过，保留实验入口。

[使用与复验](docs/TECHNICAL.md#a19-首次排名与冷启动) · [主报告](evidence/online/a19/report.json) · [DWAC 回执](evidence/online/a19/dwac.json)

## A18 深入计算后的比较复用

SI 预先生成有限排名规则。深入展开后，比较树自动复用输入未变的结果。177 个新状态中，相比 A17，总耗时下降 29.0%，P95 下降 38.2%，P99 下降 71.6%，三组进程均改善。关闭缓存后速度接近，缓存本身未显示稳定收益。逐步决策、逻辑预算和续算一致，保留实验入口。

[使用与复验](docs/TECHNICAL.md#a18-深入计算后的比较复用) · [主报告](evidence/online/a18/report.json) · [DWAC 回执](evidence/online/a18/dwac.json)

## A17 深入计算中的评分复用

在 168 个新决策状态上，A17 相对 A16 总耗时降低 15.2%，P95 降低 26.9%，P99 降低 20.1%。三组进程各自的三项指标均改善。计时含复用判断、缓存与状态复制，镜像初始化另计。逐步决策、逻辑预算和跨进程续算一致。保留为实验入口。

[使用与复验](docs/TECHNICAL.md#a17-深入计算中的评分复用) · [主报告](evidence/online/a17/report.json) · [DWAC 回执](evidence/online/a17/dwac.json)

## A16 自适应分批与尾部延迟

SI 根据备选动作和分组数量决定每批容纳多少个下界请求。204 个新状态中，相比固定 32，计入分批与调度后总耗时下降 1.2%，P95 上升 1.2%，合并样本 P99 下降 13.9%。三组进程中两组 P99 改善，未达稳定提速门槛。逐步决策和跨进程续算一致，保留为实验选项。

[使用与复验](docs/TECHNICAL.md#a16-自适应分批与尾部延迟) · [主报告](evidence/online/a16/report.json) · [DWAC 回执](evidence/online/a16/dwac.json)

## A15 按分支工作量选择

SI 按实际分组产生的下界请求数选择计算路径。在 252 个新状态上，计入工作量估算和选择后，相对 A13 固定批量总耗时下降 8.9%，P95 下降 23.6%，P99 上升 30.8%。同样复用重复评分的固定批量对照也未被全面超过。逐步决策和续算一致，保留实验入口。

[使用与验证](docs/TECHNICAL.md#a15-按分支工作量选择) · [主报告](evidence/online/a15/report.json) · [DWAC 回执](evidence/online/a15/dwac.json)

## A14 自主选择与尾部延迟

SI 根据历史胜负生成选择表，按当前预算和候选数选择计算路径。372 个新状态的逐步决策一致，2 个待定存档续算通过。计入选择开销后，自动版比固定批量版累计慢 8.1%，P95 更高，P99 略低。保留为实验选项，未改默认路径。

[使用与验证](docs/TECHNICAL.md#a14-自主选择与尾部延迟) · [主报告](evidence/online/a14/report.json) · [DWAC 回执](evidence/online/a14/dwac.json)

## A13 批量比较与计时

同一批 177 个决策状态，SI 批量版四轮均快于 A11 完整重排，平均每轮从 5.07 秒降到 2.56 秒。每轮宿主调用从 2047 次降到 627 次。222 次分支展开和 6 份跨进程续算全部通过核验。逐个状态比较，114 个更快。当前作为可选实验路径保留。

[技术手册](docs/TECHNICAL.md#a13-批量比较与计时) · [主报告](evidence/online/a13/report.json) · [追加对照](evidence/online/a13/control.json) · [DWAC 回执](evidence/online/a13/dwac.json)

## A12 增量排名与续算

SI 现在可以只更新受影响的动作。3,888 条轨迹的对照实验中，增量版与完整重排的选择和逆解一致，7 个存档续算通过。SI 内部计费减少约 46% 至 48%，本机实际运行仍较慢，保留为候选。

[机制与复验](docs/TECHNICAL.md#a12-增量排名与续算) · [实验报告](evidence/online/a12/report.json) · [DWAC 回执](evidence/online/a12/dwac.json)

## A11 动态重估与续算

[SI 重估规则](examples/revalue.si)每完成一个分支就重新比较动作的上下界，优先计算还可能改变选择的分支。6 份待定记录在新进程中续算，先给 8 再追加 40，与一次给 48 的完整状态一致。相同的 48 支限额下，动态策略比静态排序少展开 111 个子树，但重估消耗了更多执行燃料。限额 8 时有退步，暂不替换默认策略。

[续算示例与反例](docs/TECHNICAL.md#a11-动态重估与续算) · [实验清单](evidence/online/a11/seal.json) · [对照报告](evidence/online/a11/report.json) · [DWAC 回执](evidence/online/a11/dwac.json)

## A10 选择值得深入计算的分支

[SI 分配规则](examples/allocation.si)用每个分支最多还能多辨识多少个目标来排序。用完额度后，未展开的分支保留已有得分和待定标记。每例观测预算 6、每次决策最多展开 8 个子树时，216 个合成目标中，整批限额辨识 160 个，按收益和按顺序展开都辨识 162 个。收益排序没有超过同额度的顺序对照。

[计算成本与边界](docs/TECHNICAL.md#a10-选择性展开分支) · [实验清单](evidence/online/a10/seal.json) · [对照报告](evidence/online/a10/report.json) · [DWAC 回执](evidence/online/a10/dwac.json)

## A9 按计算额度决定是否再看一步

[SI 深度规则](examples/depth.si)根据两步预测和可展开的分支数量，选择继续算第三步或结束搜索。每档 216 个合成目标，固定三步在预算 4、5、6 下分别唯一辨识 72、133、158 个，均达到穷举的辨识数量，费用仍较高。每次最多展开 48 个后续子树时，预算 6 下少辨识 4 个。提前停止也可能留下更多候选。

[成本与反例](docs/TECHNICAL.md#a9-按计算额度决定深度) · [实验清单](evidence/online/a9/seal.json) · [逐组报告](evidence/online/a9/report.json) · [DWAC 回执](evidence/online/a9/dwac.json)

## A8 两步前瞻

[SI 前瞻规则](examples/horizon.si)在选择当前测点时，计算不同读数出现后还能做什么。每档 216 个合成目标，预算 4 和 5 时分别唯一辨识 79 和 139 个，达到穷举的辨识数量，但总费用更高。预算 6 时辨识 149 个，比穷举少 7 个。

[对照与失败案例](docs/TECHNICAL.md#a8-两步前瞻) · [预设清单](evidence/online/a8/seal.json) · [逐组报告](evidence/online/a8/report.json) · [DWAC 回执](evidence/online/a8/dwac.json)

## A7 由 SI 选择激励和测点

[SI 规则](examples/design.si)根据候选分歧和切换费用，决定继续读、换激励再读或保留多解。每例预算 6 时，216 个合成任务中，保持原激励唯一辨识 69 个，固定追加激励 140 个，SI 144 个，穷举最优 160 个。预算 4 时 SI 比穷举少辨识 28 个，保留为候选。

[费用与失败案例](docs/TECHNICAL.md#a7-联合选择激励和测点) · [固定清单](evidence/online/a7/seal.json) · [逐组报告](evidence/online/a7/report.json) · [DWAC 回执](evidence/online/a7/dwac.json)

## A6 由 SI 动态选点

在 216 个合成任务中，每例最多读取 3 个标量时，[SI 选点器](examples/dynamic.si)唯一辨识了 140 例，固定第三帧优先为 122 例。SI 与 Python 动态对照逐步一致。在原激励下，58 例即使读完全部位置也有多解。每例另加一次预设激励，共多读 90 个标量后，这 58 例全部唯一辨识。

[技术说明](docs/TECHNICAL.md#a6-由-si-动态选点) · [固定清单](evidence/online/a6/seal.json) · [实验报告](evidence/online/a6/report.json) · [DWAC 回执](evidence/online/a6/dwac.json)

## A5 跨任务迁移到波形反演

沿用 A4 的 SI 生成器，为四节点波形反演生成了优先读取第三帧的规则。每例最多读 3 个标量时，162 个合成任务中父代唯一辨识 30 例，子代 73 例，固定优先第三帧也是 73 例，动态最小化最坏剩余候选数的对照为 88 例。所有策略都保留了真解。子代保留为实验版本。

[复验与多解边界](docs/TECHNICAL.md#a5-波形迁移) · [预设清单](evidence/online/a5/seal.json) · [实验报告](evidence/online/a5/report.json) · [DWAC 回执](evidence/online/a5/dwac.json)

## A4 从漏检生成子规则

[SI 生成器](examples/regenerate.si)从 A3 的 324 次漏检生成了可执行的复核规则。在六节点实验的 2,520 次单点损坏中，父代误认 781 次，子代误认 382 次。按顺序补测同样数量的位置也误认 382 次。子代保留为候选，未替换父代。回滚后 5,400 条轨迹与原父代逐步一致。

[复验与成本对照](docs/TECHNICAL.md#a4-从漏检生成子规则) · [配对报告](evidence/online/a4/report.json) · [子代镜像](evidence/online/a4/child.json) · [DWAC 回执](evidence/online/a4/dwac.json)

## A3 跨拓扑与异常读数

五节点实验覆盖 21 类连通图，按同构类划分后再扩增。四种策略都拒绝了测试组 10 类共 320 张陌生图。单点损坏时差异更明显。SI 的[度数复核](examples/degree-review.si)在 1,080 次损坏中漏掉了 324 次，全部对应未测位置。完整复核漏掉 0 次。未知来源的输入仍建议完整复核。

[复验与结论边界](docs/TECHNICAL.md#a3-跨拓扑与异常读数) · [划分清单](evidence/online/a3/split.json) · [逐族数据](evidence/online/a3/report.json) · [DWAC 回执](evidence/online/a3/dwac.json)

## A2 自适应复核

[SI 选问规则](examples/adaptive.si)根据候选之间的分歧选择测量位置。在原有 54 个机制上，完整复核用 540 次测量，自适应复核用 305 次，均全部识别。19 张陌生图均返回未知。若任意改动一个读数，528 个库外扰动中有 261 个被误认。仅在下述模型假设成立时使用该优化。

[适用条件与反例](docs/TECHNICAL.md#a2-自适应复核) · [实验数据](evidence/online/a2/report.json) · [DWAC 回执](evidence/online/a2/dwac.json)

## A1 按需测量

策略每次只能取得一个探针的读数。预算不足时停止读取，已经拿到的证据仍可用于回答。固定 G50，在 77 个合成样本上比较三种策略和 0 至 10 次测量预算。[2,541 条轨迹](evidence/online/a1/traces.json)通过独立回放。

每例最多测 6 次时，单次复核识别了 54 个已知机制中的 50 个，另外 4 个预算耗尽。完整复核在这一预算下没有识别出任何已知机制。下一轮要验证怎样选择最有用的复核问题。

```console
python -B -m experiments.online.replay
python -B -m unittest discover -s tests -p test_online.py
```

[运行与证据说明](docs/TECHNICAL.md#a1-按需测量实装) · [逐预算数据](evidence/online/a1/report.json)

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
