# idea-factory-top3 DMZ 消毒代理 —— 跑在 L3 核心区私域机。
FROM python:3.12-slim
RUN pip install --no-cache-dir "mcp>=1.2"
COPY top3_proxy.py /app/top3_proxy.py
WORKDIR /app
EXPOSE 8100
# TOP3_URL / TOP3_KEY 运行时经 -e 注入(真 key 不进镜像/不进 git)
CMD ["python", "top3_proxy.py"]
