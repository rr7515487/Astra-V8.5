"""定时驻留的等待边界。时钟和状态读取由调用方提供。"""


def wait_timed(pid, deadline, clock, read, flower_due):
    while clock.monotonic() < deadline:
        position = read()
        if not position.ok or position.on_ladder or position.pid != pid or flower_due():
            break
        clock.sleep(0.05)
