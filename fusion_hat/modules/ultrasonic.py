import time
from ..pin import Pin
import threading

class Ultrasonic():
    """
    Ultrasonic sensor module.

    Args:
        trig (Pin): Trigger pin object.
        echo (Pin): Echo pin object.
        timeout (float, optional): Maximum time to wait for an echo, in seconds.
            Default is 0.03 (covers the full ~4 m range of an HC-SR04).

    Raises:
        TypeError: If trig or echo is not a Pin object.

    Readings:
        ``read()`` returns the distance in centimetres, or ``NO_ECHO`` (-1)
        when no echo came back (nothing in range). ``read_raw()`` also
        returns ``NO_ECHO`` (-1) for "no echo", and ``ERROR`` (-2) for a real
        error: the echo line is stuck high before the trigger, or the pulse
        is too short to be a real measurement.
    """
    SOUND_SPEED = 343.3 # ms
    """Sound speed in meters per second."""
    NO_ECHO = -1
    """Return value: no echo came back (out of range)."""
    ERROR = -2
    """Return value: invalid echo (line stuck high, or pulse too short)."""
    ECHO_IDLE_TIMEOUT = 0.3
    """Seconds to wait for a previous echo to end before triggering again."""
    MIN_PULSE = 0.0001
    """Shortest echo pulse (seconds) accepted as a real measurement (~1.7 cm)."""

    def __init__(self, trig, echo, timeout=0.03):
        """
        Initialize Ultrasonic sensor module.

        :param trig: Trigger pin object.
        :type trig: fusion_hat.Pin
        :param echo: Echo pin object.
        :type echo: fusion_hat.Pin
        :param timeout: Maximum time to wait for an echo, in seconds. Default is 0.03.
        :type timeout: float
        """
        if not isinstance(trig, Pin):
            raise TypeError("trig must be fusion_hat.Pin object")
        if not isinstance(echo, Pin):
            raise TypeError("echo must be fusion_hat.Pin object")

        self.timeout = timeout

        trig.close()
        echo.close()
        self.trig = Pin(trig._pin_num)
        self.echo = Pin(echo._pin_num, mode=Pin.IN, pull=Pin.PULL_DOWN)

        self.thread_read_interval = 0.02
        self.thread = None
        self.thread_started = False
        self.thread_value = self.NO_ECHO

    def read_raw(self):
        """
        Read raw distance value from ultrasonic sensor.

        The echo line is given time to return to idle (low) before a new
        trigger, so the tail of a previous, unanswered ping cannot leak into
        this reading.

        Returns:
            float: Distance in centimeters. Returns ``NO_ECHO`` (-1) if no
                echo came back within ``timeout`` (nothing in range), or
                ``ERROR`` (-2) if the echo line is stuck high before the
                trigger or the pulse is too short to measure.
        """
        # A ping without a reply can leave echo high for a while (~38 ms).
        # Wait for the line to go idle before starting the next measurement.
        idle_deadline = time.monotonic() + self.ECHO_IDLE_TIMEOUT
        while self.echo.value() == 1:
            if time.monotonic() > idle_deadline:
                return self.ERROR
            time.sleep(0.0001)

        self.trig.off()
        time.sleep(0.001)
        self.trig.on()
        time.sleep(0.00001)
        self.trig.off()

        timeout_start = time.monotonic()
        while self.echo.value() == 0:
            if time.monotonic() - timeout_start > self.timeout:
                return self.NO_ECHO
        pulse_start = time.monotonic()

        while self.echo.value() == 1:
            if time.monotonic() - timeout_start > self.timeout:
                return self.NO_ECHO
        pulse_end = time.monotonic()

        during = pulse_end - pulse_start
        if during < self.MIN_PULSE:
            return self.ERROR
        cm = round(during * self.SOUND_SPEED / 2 * 100, 2)
        return cm

    def read_with_retry(self, times=10):
        """
        Read distance value with retry mechanism.

        Args:
            times (int, optional): Number of retry attempts. Default is 10.

        Returns:
            float: Distance in centimeters. Returns NO_ECHO (-1) if no valid
                reading was obtained in any of the attempts.
        """
        for _ in range(times):
            value = self.read_raw()
            if value > 0:
                return value
        return self.NO_ECHO

    def read(self):
        """
        Read distance value.

        Returns:
            float: Distance in centimeters. Returns -1 if thread is running,
                otherwise returns the last read value.
        """
        if self.thread is not None and self.thread_started:
            return self.thread_value
        else:
            return self.read_with_retry()

    def thread_read_loop(self):
        """
        Thread loop for reading distance value periodically.
        """
        while self.thread_started:
            self.thread_value = self.read_with_retry()
            time.sleep(self.thread_read_interval)

    def start_thread(self, interval=0.01):
        """
        Start the thread for reading distance value periodically.

        Args:
            interval (float, optional): Interval duration in seconds. Default is 0.01.
        """
        if self.thread is None:
            self.thread_started = True
            self.thread_read_interval = interval
            self.thread = threading.Thread(target=self.thread_read_loop, daemon=True)
            self.thread.start()
    
    def stop_thread(self):
        """
        Stop the thread for reading distance value.
        """
        self.thread_started = False
        if self.thread is not None:
            self.thread.join()
            self.thread = None
