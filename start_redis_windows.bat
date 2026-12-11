@echo off
docker run -d --name emp-redis -p 6379:6379 redis:7-alpine
if errorlevel 1 echo If the container already exists, run: docker start emp-redis
