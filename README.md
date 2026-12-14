# 铝铝顺 · 官网与使用统计

`public/official/` 存放产品介绍、演示视频、下载入口和 Windows 更新清单。`usage-api/` 存放客户端启动统计、三维网页访问统计和管理查询接口。[线上官网](https://lls.shuoyue.cloud/official/)

## 本机预览官网

在仓库根目录运行以下命令，打开 [本机官网](http://127.0.0.1:8081/official/)。

```powershell
python -m http.server 8081 --bind 127.0.0.1 --directory public
```

官网入口为 `public/official/index.html`，更新清单为 `public/official/api/v1/windows/trial.json`。Windows 安装包由官网指向的下载渠道单独分发。

## 单独运行统计接口

在仓库根目录另开 PowerShell，使用 Python 3.10 或更高版本。设置本机测试密码时最多输入 64 个字符。

```powershell
$env:LVLVSHUN_USAGE_ADMIN_PASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host '设置本机统计查询密码' -AsSecureString)).Password
python .\usage-api\server.py --host 127.0.0.1 --port 8310 --data-dir .\data
```

访问 [接口健康检查](http://127.0.0.1:8310/health)。本机统计数据和随机盐值会写入 `data/`。

要让 `/official/usage/` 查询统计，需由同一站点的反向代理将下列三个精确路径转发到 `127.0.0.1:8310`，并保持原请求路径。其余官网请求由静态文件服务处理。

- `/official/api/v1/trial-usage/launch`
- `/official/api/v1/trial-usage/stats`
- `/official/api/v1/web3d-usage/visit`

生产环境中的统计数据库、随机盐值和管理员密码单独管理。[统计接口说明](usage-api/README.md)

## 许可证

本项目的原创代码使用 [MIT 许可证](LICENSE)。品牌标识、宣传图片、视频和站外下载的安装包各自保留原有授权。
