# 铝铝顺匿名使用频率接口

该目录保存官网动态接口的可维护源。它与服务器主业务 `/home/ubuntu/lvlvshun`、生产数据库和 `/var/www/lvlvshun-official` 静态站完全分开。

接口接收随机安装编号、电脑名称、Windows 版本及版本号、系统架构、客户端版本、渠道和 `launch` 事件。随机编号在写库前使用服务端独有盐值做 HMAC-SHA-256；数据库不保存原编号、Windows 用户名、IP、MAC、硬盘序列号、客户、订单、金额、材料、收款、图纸、SQLite、Excel 或文件路径。Nginx 对该精确路径关闭访问日志，不向服务传递来源 IP。

服务器部署位置：

- 程序：`/opt/lvlvshun-official-api`
- 数据：`/var/lib/lvlvshun-official-api`
- 服务：`lvlvshun-official-api.service`
- 回环端口：`127.0.0.1:8310`
- 公网接口：`https://lls.shuoyue.cloud/official/api/v1/trial-usage/launch`

聚合统计可通过服务器命令查看：

```bash
sudo -u lvlvshunapi python3 /opt/lvlvshun-official-api/stats.py
```

内部统计页为 `https://lls.shuoyue.cloud/official/usage/`。密码由服务器受限环境文件提供，不写入静态 HTML、CSS、JavaScript 或项目源码；校验通过后返回电脑名称、Windows 信息、系统架构、客户端版本、首次/最近使用、启动次数和聚合汇总，不返回原始安装编号、内部安装哈希或任何业务资料。管理接口使用独立的 Nginx 低频限流、关闭访问日志并禁止缓存。

如使用者提供软件设置文件中的随机安装编号并要求删除统计，可用受限维护命令精确清除该编号的全部聚合记录：

```bash
sudo -u lvlvshunapi python3 /opt/lvlvshun-official-api/remove_installation.py <随机安装编号>
```

部署和修改前必须按服务器协作锁、备份、`nginx -t`、精确服务重启、HTTPS 验证与维护文档同步流程执行。不得重启 `lvlvshun.service`。
