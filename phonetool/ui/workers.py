"""后台线程封装：把耗时的数据处理放到 QThread 中执行，保持界面流畅。"""

from __future__ import annotations

import threading

from PySide6.QtCore import QThread, Signal

from phonetool.core.processor import Cancelled


class Worker(QThread):
    """在后台线程运行一个核心处理函数，通过信号回传进度与结果。

    用法：
        worker = Worker(core.merge_files, paths, output)
        worker.done.connect(on_done)
        worker.progress.connect(on_progress)
        worker.error.connect(on_error)
        worker.cancelled.connect(on_cancel)
        worker.start()
    """

    progress = Signal(int, int)   # (已处理行数, 已输出行数)
    phase = Signal(str)           # 阶段文案
    done = Signal(object)         # 结果 dict
    error = Signal(str)           # 错误堆栈
    cancelled = Signal()          # 用户取消

    def __init__(self, target, *args, **kwargs):
        super().__init__()
        self._target = target
        self._args = args
        self._kwargs = kwargs
        self._cancel = threading.Event()

    def cancel(self):
        self._cancel.set()

    def run(self):
        try:
            kwargs = dict(self._kwargs)
            kwargs["progress"] = self.progress.emit
            kwargs["cancel"] = self._cancel.is_set
            kwargs["phase"] = self.phase.emit
            result = self._target(*self._args, **kwargs)
            self.done.emit(result)
        except Cancelled:
            self.cancelled.emit()
        except Exception:  # noqa: BLE001
            import traceback
            self.error.emit(traceback.format_exc())
