"""需求装配模型子进程的管道与生命周期管理。

从 ai_requirement_chat_run 拆出（单文件行数治理）：
- StderrTail：后台持续排空 stderr，只保留尾部，避免约 64KB 后父子互锁；
- IdleWatchdog：每读到一条 stdout 记录就重置的空闲看门狗；
- spawn_agent / close_process / write_json_line：进程启动、收尾与断管保护。
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import threading
from collections import deque
from typing import Any

from app.prototype import paths
from app.services import ai_config_service

STDERR_TAIL_CHARS = 8000
ERROR_STDERR_CHARS = 2000


class StderrTail:
    """后台读 stderr，保留尾部若干字符；进程写满管道也不会阻塞。"""

    def __init__(self, limit: int = STDERR_TAIL_CHARS) -> None:
        self.limit = limit
        self._parts: deque[str] = deque()
        self._size = 0
        self._lock = threading.Lock()

    def start(self, pipe: Any) -> None:
        if pipe is None:
            return
        thread = threading.Thread(target=self._drain, args=(pipe,), daemon=True)
        thread.start()

    def _drain(self, pipe: Any) -> None:
        try:
            for line in pipe:
                with self._lock:
                    self._parts.append(line)
                    self._size += len(line)
                    while self._size > self.limit and self._parts:
                        self._size -= len(self._parts.popleft())
        except (OSError, ValueError):
            return

    def text(self) -> str:
        with self._lock:
            return "".join(self._parts).strip()


def log_stderr_if_any(message: str, stderr: StderrTail | None) -> str:
    """stderr 尾部只写服务端日志，对外只回固定通用文案。"""
    tail = stderr.text() if stderr is not None else ""
    if tail:
        logging.getLogger(__name__).warning(
            "需求装配子进程 stderr 尾部：%s", tail[-ERROR_STDERR_CHARS:]
        )
    return message


class IdleWatchdog:
    """空闲看门狗：touch() 重置计时；超时后杀掉进程并标记 fired。"""

    def __init__(self, proc: subprocess.Popen[str], seconds: float) -> None:
        self.proc = proc
        self.seconds = seconds
        self.fired = False
        self._timer: threading.Timer | None = None
        self._lock = threading.Lock()
        self._generation = 0
        self.touch()

    def touch(self) -> None:
        with self._lock:
            if self.fired:
                return
            if self._timer is not None:
                self._timer.cancel()
            self._generation += 1
            generation = self._generation
            timer = threading.Timer(self.seconds, self._expire, args=(generation,))
            timer.daemon = True
            self._timer = timer
            timer.start()

    def _expire(self, generation: int) -> None:
        with self._lock:
            if generation != self._generation:
                return
            self.fired = True
            if self.proc.poll() is None:
                self.proc.kill()

    def cancel(self) -> None:
        with self._lock:
            self._generation += 1
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None


def write_json_line(proc: subprocess.Popen[str], payload: dict[str, Any]) -> bool:
    """向子进程 stdin 写一行 JSON；断管时静默失败，由读取端收尾。"""
    if proc.stdin is None:
        return False
    try:
        proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
        proc.stdin.flush()
    except (BrokenPipeError, ValueError):
        return False
    return True


def spawn_agent() -> subprocess.Popen[str] | dict[str, str]:
    """启动 Pi 双向会话进程；失败时返回错误事件。"""
    if not (ai_config_service.MODELS_PATH.exists() and ai_config_service.SETTINGS_PATH.exists()):
        return {
            "type": "error",
            "error": "共享 AI 配置不完整，请先在 Agent 配置中完成模型设置",
        }
    node = shutil.which("node")
    if not node:
        return {"type": "error", "error": "未找到 Node.js，无法启动 Pi 会话"}
    cli = paths.AGENT_CODE_DIR / "requirement-agent" / "src" / "requirement-cli.js"
    if not cli.exists():
        return {"type": "error", "error": "需求装配 Pi 会话入口不存在"}
    try:
        return subprocess.Popen(
            [node, str(cli), "--stream"],
            cwd=paths.AGENT_CODE_DIR,
            env=ai_config_service.agent_env(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
    except OSError:
        return {"type": "error", "error": "无法启动 Pi 会话"}


def close_process(proc: subprocess.Popen[str]) -> None:
    if proc.stdin is not None and not proc.stdin.closed:
        try:
            proc.stdin.close()
        except (BrokenPipeError, ValueError):
            pass
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
