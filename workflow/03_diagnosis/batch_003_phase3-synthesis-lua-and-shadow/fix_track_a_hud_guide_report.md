已完成 Track A 四阶段 HUD、安全克隆和 30 秒木桩自动验收，全部回归测试通过。

### 游戏内使用流程

1. 登录后按 HUD 提示输入 `/boc tracka`，安全克隆当前 Cat2 配置，保留原配置。
2. 输入 `/boc macro`，将 **BoC Brain** 拖到动作条。
3. 对木桩连续按宏 30 秒，自动刷盘、回读并核验因果确认和序号连续性。
4. 验收通过后直接进入 UTK 采集实战，无需 `/reload`。

| 命令 | 功能 |
|---|---|
| `/boctracka cost20` | 保存横扫耗怒 20 |
| `/boctracka cost30` | 保存横扫耗怒 30 |
| `/boctracka status` | 查看采集及验收状态 |
| `/boctracka reset_smoke` | 重置验收，从下一场战斗重新开始 |

### 验证结果

| 检查项 | 结果 |
|---|---:|
| 10 套 pytest | **334 passed** |
| 子测试 | **129 passed** |
| 失败 / 错误 / 跳过 | **0 / 0 / 0** |
| 新增 Lua 回归测试 | 15/15 |
| Lua 5.0.3 `luac -p` | 20/20 |
| 禁用语法 | 0 |
| TOC 初始化 | 18/18 |
| M3 探针 | 9/9 |

Track B 的 `EnsureZeroConfiguration` 函数体保持字节一致。两个受保护文件哈希未变，`liveMode`、`allow_o4`、`allow_1t_precast` 均保持 `false`。

### 提交与文件指纹

嵌套仓库 `brainofcat/v2-phase3` 已提交新增测试。

**Commit SHA**
```text
c461419193db1a4fed89c0184f18f0db347155d9
```

**`addon/Cat2ZeroConfigBridge.lua` SHA-256**
```text
72582042e7c50f5f21be6072a0fe72e71fb6304e4c2be0112170f06b990c67e6
```

**`addon/Runtime.lua` SHA-256**
```text
300b84ecef43af2f8b8b4f9bef5012bbd419e23f9d34b149459d353b765253c0
```

根目录两个 Lua 文件已直接更新。受保护分支及 `.track-a-stage-f943mcuo/` 均未改动。

**验证边界**：已使用真实 Lua 5.0.3 和已安装的 Cat2 接口完成模拟验收，尚未进入游戏客户端实测。客户端缺少 `ReadCustomFile` 时会明确显示“未回读”，仅依据成功写入的记录验收。