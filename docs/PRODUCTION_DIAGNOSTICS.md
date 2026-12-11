# Ekiden 生产只读诊断

这是待管理员安装的接口。合并代码不会开通账户或安装程序。应用镜像、原有部署准入和 `/api/health` 响应均保持原样。

```text
已授权的操作者 → 手动选择模块 → main 的 GitHub Actions → 专用 SSH 密钥 + 固定服务器公钥
                                                           ↓
受限管理端也可通过 SSH 发起 ────────────────────→ ekiden-diag 的 ForceCommand
                                                           ↓
                 sudo 精确枚举 → root 持有的诊断程序 → 只读采样 → 私有 JSON
                                                                     ↓
                                   Runner 验证完整响应与退出码 → 公开摘要
```

## 怎样解释一次诊断

| 命令 | 能证明什么 | 限制 |
| --- | --- | --- |
| `diagnose-build` | 专用 Buildx 实例记录是否为 `ekiden-source`、驱动、节点、本地 endpoint、容器、镜像、HostConfig、挂载、参数、cgroup v2 父级及三项实际限额 | 静态核验与正在运行的构建器证据。不会启动 worker 探针。重启后的持久性需在将来自然重启后重新取样。 |
| `diagnose-system` | CPU 核数及短间隔利用率、1/5/15 分钟负载、内存、Swap、磁盘、Docker 存储、构建器内存和 OOM 计数、开机时长、Ubuntu 重启标记 | 系统指标为瞬时或累计观测。Docker 文件系统已用量可包含其他文件；Docker 四类空间为 CLI 的舍入估计，有共享层，不宜相加。昂贵的空间统计受时间和总输出限制。客户端超时无法证明 Docker 守护进程已立刻停止统计，业务高峰避免使用 system 和 all。 |
| `diagnose-release` | 受保护 `current.json` 的 SHA、运行容器实际镜像的 OCI revision、镜像 ID 比对、版本一致性 | 无法验证时为 `unknown`。既有状态未记录激活时刻或最近部署结果、失败阶段及错误码。保留的 ready 记录不证明有待激活版本。失败运行可另看该次 Actions 已脱敏日志。 |
| `diagnose-health` | 固定 Compose 项目 ekiden 的 web 服务是否运行、健康状态、重启次数、运行时长、固定回环地址的 HTTP 状态与 JSON 契约 | 不接受 URL、不跟随重定向。HTTP 健康单项不能证明版本。多容器歧义时不挑选其中之一。 |
| `diagnose-all` | 一次有界采集返回上述四组完整字段 | 缺证保留 `unknown`。明确失败优先于未知，不能把成功收到回执当作全部正常。 |

系统模块先读取构建器的内存、Swap 和 OOM 计数，最后才请求一次 Docker 空间统计。采集总时限仍为 12 秒，Docker 命令预留 0.5 秒用于清理和返回。空间统计最多使用剩余预算中的 6 秒，其他单次 Docker 调用仍不超过 3 秒。若空间统计超时，仅镜像、容器、卷和构建缓存这四项会标为 `unknown` / `TIMEOUT`。先前缺证的发布历史保留 `UNAVAILABLE`，已确认的失败仍然计为失败。超时不会自动重试。

固定字段目录见 [ekiden_diagnostic_fields.py](../ops/ekiden_diagnostic_fields.py)。`expected: "observed"` 表示仅采集这一项，不对机器设容量门槛。`collected_at` 为服务器 UTC 快照时间。服务端正式入口标记 `source: "server"`，合成采集的默认值是 `"fixture"`。Runner 拒绝后者。标识本身不提供身份认证，要同时核对主机公钥及运行来源。隔离测试里的时间与数值均为夹具，不能充作生产观测。以管理员提供的事故为例，之前 Docker 声明禁止额外 Swap，但内核实际无限制。合成回执中对应检查行如下（非生产采样，非完整报文）。

```json
{"name":"memory_swap_max","status":"fail","expected":0,"actual":"max","error_code":"BUILD_LIMITS_INVALID"}
```

`unknown` 的 actual 是 JSON null。公开摘要中 `withheld` 表示原始值经过验证，仅在私有 SSH 响应可见。数值不符时仍发布检查名和错误码。CPU、内存、水位、OOM 次数、运行时长等精确数值不会进入公共日志。公开版本号须先通过 40 位格式验证，并存在于工作流对本次公开 main 的至多一万个祖先提交的清单中。这不会把 main 冒充为线上版本。未知键、重复键、缺项、类型错误、摘要状态矛盾、超过 64 KiB 或 SSH 非零均不发布原始响应。无需上传 artifact。诊断 job 成功表示取得可信格式的回执；请继续检查 `overall_status` 和各行。

构建器检查只打开 `/etc/ekiden/source-docker/buildx/instances/ekiden-source` 的 root 管理记录，核对 Name、Driver、Nodes 和 Endpoint，不拨号访问记录中的地址。实例存储结构不兼容时返回未知。诊断还读取固定容器的实际约束，复用部署器的镜像配置和父级 cgroup 检查。定期比较部署器 `verify_builder` 与隔离夹具的验收结果；部署校验仍有独立决定权。

## 一次性安装，仅供另行授权的管理员

下面适用于 Ubuntu、Python 3.10+、系统 OpenSSH、sudo、systemd-tmpfiles 和既有源码部署已经安装的主机。保持另一个现有管理员会话。首次安装的各段命令须在同一 root Bash 会话中按顺序运行，从经过独立核对的发布目录开始。任一步失败立即停下，避免跳到下一节。首次安装步骤拒绝复用已有名称；升级时应先撤销诊断公钥并按已核验版本做备份。不要在生产机使用本地未审阅分支或远端可变脚本。

1. 从受信任发布端取得固定提交与独立 SHA-256 清单，核对源码字节。验明当前 sshd 主配置位置、Include、Ubuntu 服务单元及部署所用的 Docker 配置目录。以下示例仅在实际使用 `/etc/ssh/sshd_config` 和 `ssh.service` 时适用。核对 `/usr/local/libexec/ekiden-source.py` 与此发布基线一致；它提供既有配置和 Docker cgroup 父级检查。检查根目录到 libexec、Docker 与 Buildx 配置、状态记录和 SSH 配置各级路径没有未受信链接、普通用户写权、可写 ACL 或不受信插件。仅允许 root 管理这些位置。核实 `/run/lock` 为 root 管理，如允许普通账户创建文件，须设置 sticky bit。既有部署锁如存在，必须是 root 持有、无组或其他写权的常规文件。检查 `systemd-tmpfiles` 支持只对新文件设权限的冒号语法。

```bash
set -euo pipefail
umask 077
test "$(id -u)" = 0
cmp ops/ekiden-source.py /usr/local/libexec/ekiden-source.py
/usr/sbin/sshd -t
/usr/sbin/visudo -c
/usr/sbin/visudo -cf ops/ekiden-diagnostic.sudoers
systemctl is-active ssh.service
namei -l /usr/local/libexec/ekiden-source.py /etc/ekiden/source-builder.json /etc/ekiden/source-docker /run/lock
! getent passwd ekiden-diag || exit 1
! getent group ekiden-diag || exit 1
for f in /etc/ssh/ekiden-diag.keys /etc/sudoers.d/ekiden-diagnostic /usr/local/libexec/{ekiden-diagnostics.py,ekiden_diagnostic_fields.py,ekiden-diagnostic-command} /etc/tmpfiles.d/ekiden-diagnostics.conf /run/ekiden-diagnostics /var/lib/ekiden-diag; do
  [[ ! -e "$f" && ! -L "$f" ]] || exit 1
done
backup=$(mktemp -d /root/ekiden-diag-install.XXXXXXXX)
cp -p /etc/ssh/sshd_config "$backup/sshd_config.before"
```

2. 管理电脑生成**全新的诊断专用** Ed25519 密钥对，不复用部署或管理员密钥。私钥只存入专用受保护环境的 Secret，禁止发给模型、粘贴进命令记录或提交到仓库。通过管理员已有可信通道取得服务器 Ed25519 **主机**公钥，并独立核实指纹。请勿信任初次网络扫描所得指纹。把**客户端诊断公钥**通过可信途径交给 root，以下以 `$backup/client.pub` 为存放位置。该文件须是单行 OpenSSH 原始公钥，不含任何选项。确认它的指纹确实对应新的诊断身份。

3. 安装文件，仅此诊断账户使用。先准备没有可用 SSH 公钥的受限账户，再启用密钥。不要加入 docker、sudo、adm、部署组或授予 socket ACL。即使部署账户本身能部署，也不能更改诊断的程序、组、配置、sudoers、SSH 公钥或家目录。

```bash
install -o root -g root -m 0755 ops/ekiden-diagnostics.py /usr/local/libexec/ekiden-diagnostics.py
install -o root -g root -m 0644 ops/ekiden_diagnostic_fields.py /usr/local/libexec/ekiden_diagnostic_fields.py
install -o root -g root -m 0755 ops/ekiden-diagnostic-command /usr/local/libexec/ekiden-diagnostic-command
install -o root -g root -m 0644 ops/ekiden-diagnostics.tmpfiles /etc/tmpfiles.d/ekiden-diagnostics.conf
systemd-tmpfiles --create /etc/tmpfiles.d/ekiden-diagnostics.conf
install -o root -g root -m 0440 ops/ekiden-diagnostic.sudoers /etc/sudoers.d/ekiden-diagnostic
/usr/sbin/visudo -c
install -d -o root -g root -m 0755 /var/lib/ekiden-diag
```

4. 将独立的 `Match User ekiden-diag` 块放到已核实的主配置**末尾**。先检查候选配置。用实际管理网络和账户替换提示，比较现有管理员与部署账户的有效配置，保持不变。若站点使用地址相关 Match、证书授权、外部密钥提供程序或自定义 PAM，请验证所有适用来源；不能确认时先停止。不要通过给诊断账户解除限制来解决认证问题。

```bash
cp -p "$backup/sshd_config.before" "$backup/sshd_config.proposed"
printf '\n' >> "$backup/sshd_config.proposed"
cat ops/ekiden-diagnostic.sshd >> "$backup/sshd_config.proposed"
/usr/sbin/sshd -t -f "$backup/sshd_config.proposed"
read -rp '已有管理用户名: ' admin_user
read -rp '实际管理员来源 IP: ' admin_ip
read -rp '预期诊断客户端来源 IP: ' diag_ip
host=$(hostname)
for user in "$admin_user" ekiden-deploy; do
  before=$(/usr/sbin/sshd -T -C "user=$user,host=$host,addr=$admin_ip")
  after=$(/usr/sbin/sshd -T -f "$backup/sshd_config.proposed" -C "user=$user,host=$host,addr=$admin_ip")
  [[ "$before" == "$after" ]] || exit 1
done
/usr/sbin/sshd -T -f "$backup/sshd_config.proposed" -C "user=ekiden-diag,host=$host,addr=$diag_ip" > "$backup/effective"
for setting in 'forcecommand /usr/local/libexec/ekiden-diagnostic-command' 'disableforwarding yes' 'permittty no' 'permittunnel no' 'permituserrc no' 'authenticationmethods publickey' 'authorizedkeysfile /etc/ssh/ekiden-diag.keys' 'authorizedkeyscommand none' 'trustedusercakeys none' 'passwordauthentication no' 'kbdinteractiveauthentication no' 'permituserenvironment no'; do
  grep -Fxiq -- "$setting" "$backup/effective" || exit 1
done
# 须在本地检查 AcceptEnv 不接受环境控制项、AllowUsers/AllowGroups 仅放行预期来源。
cmp /etc/ssh/sshd_config "$backup/sshd_config.before"
test ! -L /etc/ssh/sshd_config
candidate=$(mktemp /etc/ssh/.ekiden-diag-sshd.XXXXXXXX)
cp -p "$backup/sshd_config.proposed" "$candidate"
mv -T -- "$candidate" /etc/ssh/sshd_config
/usr/sbin/sshd -t
systemctl reload ssh.service
useradd --system --user-group --no-create-home --home-dir /var/lib/ekiden-diag --shell /bin/sh ekiden-diag
id -nG ekiden-diag
sudo -l -U ekiden-diag
/usr/sbin/sshd -T -C "user=ekiden-diag,host=$host,addr=$diag_ip" > "$backup/active"
cmp "$backup/effective" "$backup/active"
```

核实组仅有 `ekiden-diag`，sudo 只允许本文件列出的五条精确命令，没有通配符或继承的其他授权。确认原管理员和部署账户仍能依其原有权限认证。实际账户创建后再重复 `sshd -T -C` 验证。保留现有管理员连接直至所有验证完成。

```bash
ssh-keygen -lf "$backup/client.pub"
awk 'NR != 1 || $1 != "ssh-ed25519" || $2 !~ /^[A-Za-z0-9+\/]+$/ || length($2) != 68 {exit 1}
     {print "restrict,command=\"/usr/local/libexec/ekiden-diagnostic-command\" " $1 " " $2}
     END {if (NR != 1) exit 1}' "$backup/client.pub" > "$backup/key.restricted"
install -o root -g root -m 0644 "$backup/key.restricted" /etc/ssh/ekiden-diag.keys
```

在管理终端用 `printf '%s\n' "$backup"` 查看并私下保存备份路径以便回滚。只需重载一次 sshd 以采用账户级 Match。更换这个管理员持有的公钥文件无需再次 reload。无需重启 Docker、BuildKit、Web、数据库或主机。

## 安装后只读验收和今后读取

先在管理员可信终端用独立私钥及固定主机公钥连接，调用 `diagnose-build`、`diagnose-release`、`diagnose-health`。使用同样连接发出含额外参数的诊断请求，必须被拒绝。不要以部署命令测试权限。确认账户不具 Docker socket 访问权、网站健康不受影响、原部署账户的有效授权未变化。在部署窗口外运行诊断；部署与采集同时争用已有部署锁时，后到的一方会按当前规则立即拒绝，无自动重试。服务器采集上限 12 秒，连续两次取得 gate 至少间隔 5 秒。门锁与部署锁只读打开，采集器不重建缺失锁。

```bash
# 客户端的 KNOWN 文件仅含已核实的 ekiden-diagnostics ssh-ed25519 公钥记录
ssh -F /dev/null -nT -o HostKeyAlias=ekiden-diagnostics -o HostKeyAlgorithms=ssh-ed25519 \
  -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$KNOWN" -o GlobalKnownHostsFile=/dev/null \
  -o BatchMode=yes -o IdentitiesOnly=yes -o ClearAllForwardings=yes -i "$DIAGNOSTIC_KEY" \
  -p "$PORT" -l ekiden-diag -- "$HOST" diagnose-build
```

在 GitHub 设置独立环境 **production-diagnostics**，仅允许受保护的 main 访问；授权主体只包括需要发起诊断的人员。根据仓库设置增加环境人工批准。不能约束分支时不要配置私钥。秘密仅放在该环境，不放在整个仓库，禁止复用生产部署环境。Secret 名为 `DIAG_SSH_KEY`（专用客户端私钥）、`DIAG_HOST`、`DIAG_PORT`、`DIAG_KNOWN_HOST`。最后一个的格式必须是 **单行** `ekiden-diagnostics ssh-ed25519 <已核实主机公钥的68字符数据>`，无注释或尾随换行。工作流没有构建、发布、部署保护绕过或定时入口。SSH 连接禁止转发、交互式密码和首次连接自动接受。

在获准启用后，具备对应 Actions 权限的操作者可从 GitHub **Actions → Production diagnostics (manual read only) → Run workflow** 选择 main 与模块。Codex 和 ChatGPT 只需读取现有运行的公开摘要；读取方无需 SSH 密钥或触发权限。例如：

```bash
gh run list --repo stagnantwater657/ekiden-database --workflow diagnose-production.yml --branch main --limit 5
gh run view RUN_ID --repo stagnantwater657/ekiden-database --log
```

核对 workflow 名、main 提交、run ID、最终状态及回执时间，引用校验步骤产生的完整 JSON。历史 run 只代表当时。ChatGPT 若无法通过其当前连接读取 Actions 日志，由获准人员提供该运行的已脱敏 JSON。没有实现实时监听或自动触发。

## 回滚与业务数据范围

先从 GitHub 环境撤销专用私钥，并**先删除诊断授权公钥再撤销账户约束**。仅对本次创建的固定文件执行下列命令。保持管理员会话，等当前短时采集完成。若 sshd 配置在安装后又被他人修改，则保留其他人的修改，人工移除本块、重新做有效配置比较。下面的回滚适用于已经安装成功的实例。新开 root Bash 并提供安装时保留的完整备份路径。若安装中途失败或任一校验未通过，保持原管理会话，按实际安装清单逐项恢复，禁止跳过验证覆盖配置。

```bash
set -euo pipefail
umask 077
test "$(id -u)" = 0
read -rp '输入本次安装保留的私有备份目录: ' backup
[[ "$backup" =~ ^/root/ekiden-diag-install\.[A-Za-z0-9]{8}$ && -d "$backup" && ! -L "$backup" ]] || exit 1
[[ "$(stat -c '%u:%a' "$backup")" == 0:700 ]] || exit 1
for file in "$backup/sshd_config.before" "$backup/sshd_config.proposed" /etc/ssh/sshd_config; do
  [[ -f "$file" && ! -L "$file" && "$(stat -c '%u' "$file")" == 0 ]] || exit 1
done
cmp /etc/ssh/sshd_config "$backup/sshd_config.proposed" || exit 1
/usr/sbin/sshd -t -f "$backup/sshd_config.before" || exit 1
rm -f -- /etc/ssh/ekiden-diag.keys /etc/sudoers.d/ekiden-diagnostic
/usr/sbin/visudo -c
userdel ekiden-diag || exit 1
cmp /etc/ssh/sshd_config "$backup/sshd_config.proposed" || exit 1
restore=$(mktemp /etc/ssh/.ekiden-diag-restore.XXXXXXXX)
cp -p "$backup/sshd_config.before" "$restore"
mv -T -- "$restore" /etc/ssh/sshd_config
/usr/sbin/sshd -t
systemctl reload ssh.service
rm -f -- /usr/local/libexec/ekiden-diagnostic-command /usr/local/libexec/ekiden-diagnostics.py \
  /usr/local/libexec/ekiden_diagnostic_fields.py /etc/tmpfiles.d/ekiden-diagnostics.conf /run/ekiden-diagnostics/gate
rmdir -- /run/ekiden-diagnostics /var/lib/ekiden-diag
```

不删除 `/run/lock/ekiden-deploy.lock`、既有部署程序、容器、镜像或任何业务文件。回滚时检查已有管理员登录及站点健康。保留管理员私有备份。

当前数据目录含赛事索引和验证报告，运行镜像没有绑定全部业务计数的已验收清单。接口不会从磁盘搜集选手记录或开放查询。若以后要核实稳定 ID、独立档案、普通成绩、驿传区间成绩、Verified PB、官方成绩观测和官方 PB 声明，应另行批准在构建时生成含七项口径、数据摘要和版本标识的只读清单，并在已有镜像身份核验之后读取。仓库提交上的离线计数只能作为该提交的证据。

[GitHub 工作流语法](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax) · [OpenSSH 强制命令和转发限制](https://man.openbsd.org/sshd_config#ForceCommand) · [GitHub CLI 读取运行](https://cli.github.com/manual/gh_run_view) · [临时锁文件声明](https://www.freedesktop.org/software/systemd/man/latest/tmpfiles.d.html)
