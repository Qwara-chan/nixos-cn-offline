# Qwara 的 NixOS 中国网络适配镜像（非官方）

**这是个人社区定制项目，与 NixOS 官方项目无隶属、授权或背书关系。**

基于 NixOS 26.11（x86_64）的中国大陆网络适配安装镜像，固定 stable commit `a70507a5bf7d2cf17e49402ec3da4471a4d2867d`。**工程验证中，尚未发布可用 ISO。**

- 目标是国内网络正常在线安装，不要求物理断网。清华、中科大镜像优先，官方缓存回退；保留官方签名校验。
- 保留官方 GNOME Live / Calamares 图形安装，默认的桌面选项、用户账户、键盘、语言、时区、分区及不自由软件选项。安装执行前要求用户确认。无默认安装密码，无自动抹盘。
- 安装后提供 flakes、nix develop、direnv/nix-direnv、Git；每周 store 优化、滚动 30 天 GC、2/8 GiB 空闲空间阈值、有限的启动代。没有预装大型 AI 依赖或强制固定未来的 Nixpkgs channel。
- 使用 NixOS 原生安装器与标准模块生成方式，保留正常兼容性。开发环境建议以项目 flake 锁定依赖，不依赖全局安装。
- 参考 [pete3n/nix-offline-iso](https://github.com/pete3n/nix-offline-iso)（MIT）；因目标已改为国内在线安装，不采用其固定账号/桌面及预构建闭包方案。
- 在公开仓库 GitHub Actions 标准免费 runner 中构建。发布前使用真实 QEMU 图形安装、重启及健康检查。CI 使用仅允许国内镜像的网络模拟；不能代替中国大陆实际网络测试。只有真实测试通过才发布。
- GitHub 单资产小于 2 GiB。若需要分卷，下载全部分卷、校验文件和重组脚本，校验重组完整 ISO 后才能写入 U 盘。
