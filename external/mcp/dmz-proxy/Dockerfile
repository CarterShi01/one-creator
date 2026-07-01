# oc-dmz-proxy —— 核心区 DMZ 消毒代理(挂 N 个"拉暴露区+消毒"工具的单容器)。
FROM python:3.12-slim
RUN pip install --no-cache-dir "mcp>=1.2"
COPY dmz_proxy.py /app/dmz_proxy.py
WORKDIR /app
EXPOSE 8100
# TOP3_URL / TOP3_KEY(及将来各工具的 *_URL/*_KEY)运行时经 -e 注入(真 key 不进镜像/不进 git)
CMD ["python", "dmz_proxy.py"]
