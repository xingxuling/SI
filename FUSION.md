# SI、RL、RCL 的第一条联合执行链

这一版沿用 SI 第 15 代的观测策略。任务是在四个带标签节点的 54 个已知机制间消歧。每一步都能在十个位置组合中选一个，施加两单位脉冲并读一个坐标。每次测量都从相同的静止背景开始。实验使用合成响应，允许精确读数。候选机制详见 [波形反演](WAVE-INVERSION.md)。

## 三门语言分别做了什么

1. SI 的 [演化规则](examples/evolve15.si) 选当前最大的未分清组，比较所有可选测量，选取分组后最大剩余组最小的测量。遇到平局沿用候选顺序。它发出新规则及父代规则。
2. RL E13 编译并运行这些规则。生成的程序可以继续调用自己的生成器。Python 链接器把长表分为每段至多十条规则，分别生成读取和分派函数，逐项检查复原结果。这样可在原有结构深度和寄存器上限内执行。
3. 共同表示是有限的决策表。输入为从起点依次获得的离散读数，输出为下一次测量名称或停止。RCL 编译目标为含有条件选择的 reckon 函数。自举编译器生成 RBC，原生 VM 执行起点及每个分支全部四种后续读数。生成的 facet 提供输入，输出由 VM 决定。
4. Python 用 VM 返回的决策和 SI 候选矩阵组织下一轮观测，再交给 SI 选择、生成。RL 还用另一套有理数参考读数独立走一遍。两条路径必须得到完全相同的分组，旧代已经分开的机制不得重新合并。
5. 最后一轮用 RCL 的输入和输出重建决策表，交给 SI 的 emit 重新发射，编译为 RL 工件，逐条验证。逆向恢复假定已知有限查询域和默认停止语义。任意 RCL 程序及其原始源码不在该恢复范围内。

## 复验

在 SI 目录使用 CPython 3.11。默认读取同级 RCL-development-20261118，也可以用 SI_RCL_DIR 指定含对应 native 和 selfhost 目录的 RCL 工程。

```powershell
python -B dwac_si.py --fusion
python -B fusion_check.py
python -B -m si run evidence/fusion/final-image.json --entry ask --args '["start"]'
```

前两条分别运行独立 DWAC 深度开发验收和固定探测基线。最后一条查询首个测量动作。后续历史按 `["answer","r1","start"]` 这样的嵌套结构传入，最新读数在外层。未覆盖路径统一返回 stop，模型身份由独立目录表给出。对候选族外的输入，stop 不保证识别正确。

[逐代工件摘要](evidence/fusion/report.json) · [独立对照](evidence/fusion/comparison.json) · [识别表](evidence/fusion/identifications.json) · [从原生结果恢复的工件](evidence/fusion/from-native.json)
