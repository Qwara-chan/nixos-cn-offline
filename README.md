# NixOS CN Offline

基于正式 NixOS 26.11（x86_64）固定 stable channel commit `a70507a5bf7d2cf17e49402ec3da4471a4d2867d` 的定制安装镜像。**当前处于工程验证阶段，不是可安装发行版。** 通过真实断网虚拟机安装、重启、健康检查之前不发布正式 ISO。

- 保留官方 Calamares 的用户账户、时区、语言、键盘、分区和最终确认。GNOME / KDE Plasma / 无桌面三种离线选项；其他桌面及不自由驱动可安装后自行选择。无默认安装密码、无自动抹盘、无自动启动安装任务。
- 安装环境禁用网络 substituters，安装后使用清华、中科大、官方二进制缓存优先级；官方签名验证不放宽。源码使用同一嵌入的 Nixpkgs 固定版本，用户以后可主动更新。
- 基础开发支持 flakes、nix develop、direnv/nix-direnv、Git；每周优化 Nix store、30 天滚动垃圾回收、2/8 GiB 空闲空间阈值、保留多代启动配置。不会预装大型 AI 依赖，也不会自行启用不必要的高权限服务。
- 原生兼容设计：使用官方 Calamares 生成目标系统配置，额外装入通用 CN module；构建多个目标的运行时闭包，而非强复制固定账号/主机配置。对于不同硬件产生的额外 derivation，须通过 VM 验证，不能声明任意硬件均可离线安装。
- 研究参考 [pete3n/nix-offline-iso](https://github.com/pete3n/nix-offline-iso) MIT，已核查其固定配置图形化方案会移除账号和桌面选择，本项目保留它们。此项目不复制该固定账号方案。

构建、实际断网验证和发布均使用公开仓库标准 GitHub Actions runner，不使用收费大运行器。正式 Release 的每个资产限制 2 GiB，大镜像会提供有序分卷与重组指令、整 ISO SHA256；所有分卷重组并核验后才能写入 U 盘。
