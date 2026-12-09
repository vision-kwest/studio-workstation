"""Command-scoped stderr reporting; never runs or changes an AWS operation."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import re
import sys
from threading import Event, Lock, Thread
import time

_current = ContextVar("studio_progress", default=None)
_ACTIVITIES = {"res": "RES bootstrap; no specific worker observed", "packages": "APT/dpkg process active",
               "compiler": "Native compiler process active", "nvidia": "NVIDIA installer active",
               "efs_build": "EFS helper pending; Rust compiler active", "efs_wait": "Waiting for EFS helper",
               "shared": "Shared software setup running", "retry": "Shared setup retry after unsuccessful exit",
               "failed": "Shared setup service failed", "complete": "Shared setup completed", "unknown": "Unknown"}
_STATES = set(("pending running stopping stopped shutting-down terminated "
               "Pending InProgress Delayed Success Cancelled Cancelling Failed TimedOut "
               "CREATE_IN_PROGRESS CREATE_COMPLETE CREATE_FAILED DELETE_IN_PROGRESS "
               "DELETE_COMPLETE DELETE_FAILED UPDATE_IN_PROGRESS UPDATE_COMPLETE UPDATE_FAILED "
               "ROLLBACK_IN_PROGRESS ROLLBACK_COMPLETE ROLLBACK_FAILED "
               "UPDATE_ROLLBACK_IN_PROGRESS UPDATE_ROLLBACK_COMPLETE UPDATE_ROLLBACK_FAILED").split())


class _Reporter:
    def __init__(self, action, scope, interval):
        self.action, self.scope = action, re.sub(r"[^A-Za-z0-9:/_.-]", "?", scope)[:200]
        self.interval, self.started, self.stream = interval, time.monotonic(), sys.stderr
        self.stop, self.lock = Event(), Lock()
        self.stage, self.last, self.observations = "Validating request", "not observed", {}
        self.observed_at = None
        self.checkpoint, self.checked_at, self.changed_at = None, None, None
        self.installation = None

    def _write(self, event):
        timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        now = time.monotonic()
        age = f"{now - self.observed_at:.1f}s" if self.observed_at is not None else "unknown"
        checkpoint = (f" readiness={self.checkpoint} checkpoint_unchanged_for={now - self.changed_at:.1f}s"
                      f" checked_age={now - self.checked_at:.1f}s" if self.checkpoint else "")
        activity = " activity=Unknown source=unavailable" if self.checkpoint else ""
        if self.installation:
            label, source, modified, sampled, restarts = self.installation
            current = time.time()
            log_age = f"{sampled - modified}s" if 0 <= modified <= sampled <= current else "unknown"
            sample_age = f"{current - sampled:.1f}s" if 0 <= sampled <= current else "unknown"
            activity = (f" activity={label} source={source} log_age_at_sample={log_age}"
                        f" sampled_at={sampled} sample_age={sample_age}"
                        f" setup_retries={restarts if restarts >= 0 else 'unknown'}")
        try:
            print(f"[{timestamp}] {self.action} scope={self.scope} "
                  f"elapsed={now - self.started:.1f}s stage={self.stage} "
                  f"last={self.last} last_age={age}{checkpoint}{activity} | {event}", file=self.stream, flush=True)
        except (OSError, ValueError):
            pass  # A closed progress pipe must never interrupt cleanup or rollback.

    def emit(self, event):
        with self.lock:
            self._write(event)

    def update(self, label, *, reset=False):
        with self.lock:
            if reset:
                self.last, self.observed_at, self.observations = "not observed", None, {}
            if label != self.stage:
                self.stage = label
                self._write("progress")

    def observed(self, service, value):
        with self.lock:
            self.last = f"{service}:{value}"
            self.observed_at = time.monotonic()
            if self.observations.get(service) != value:
                self.observations[service] = value
                self._write("observed")

    def checked(self, label):
        with self.lock:
            self.checked_at = time.monotonic()
            if label != self.checkpoint:
                self.checkpoint, self.changed_at = label, self.checked_at

    def heartbeat(self):
        while not self.stop.wait(self.interval):
            self.emit("heartbeat")


@contextmanager
def operation(action, scope, *, enabled=True, interval=10):
    reporter = _Reporter(action, scope, interval) if enabled else None
    token = _current.set(reporter)
    try:
        if reporter is None:
            yield
            return
        worker = Thread(target=reporter.heartbeat, name="studio-progress", daemon=True)
        outcome = "command finished"
        reporter.emit("started")
        worker.start()
        try:
            yield
        except BaseException as exc:
            outcome = "interrupted" if isinstance(exc, KeyboardInterrupt) else "failed"
            raise
        finally:
            reporter.stop.set()
            worker.join()
            reporter.emit(outcome)
    finally:
        _current.reset(token)


def enabled():
    return _current.get() is not None


def stage(label, *, reset=False):
    if reporter := _current.get():
        reporter.update(label, reset=reset)


def stack_label(stack):
    name = stack.split("/")[1] if stack.startswith("arn:") and "/" in stack else stack
    name = re.sub(r"[^A-Za-z0-9-]", "?", name)[:128]
    reporter = _current.get()
    safety = name.startswith("studio-expiry-") and (reporter is None or name != reporter.scope)
    return ("safeguards stack " if safety else "workstation stack ") + name


def stack_events(stack, response):
    """Render the latest matching events; AWS returns them newest first."""
    reporter = _current.get()
    if reporter is None:
        return
    if response is None:
        reporter.emit("CloudFormation observation unavailable; native waiter continues")
        return
    events = response["StackEvents"]
    if not isinstance(events, list) or any(not isinstance(event, dict) for event in events):
        raise ValueError("Unexpected CloudFormation event response")
    matching = [e for e in events if isinstance(e, dict) and
                (e.get("StackId") == stack or not stack.startswith("arn:") and e.get("StackName") == stack)]
    latest = [next((e for e in matching if e.get("ResourceType") == kind and
                   e.get("LogicalResourceId") == (e.get("StackName") if kind == "AWS::CloudFormation::Stack" else "Workstation")), {})
              for kind in ("AWS::CloudFormation::Stack", "AWS::EC2::Instance")]
    values = []
    for label, event in zip(("stack", "Workstation"), latest):
        state = event.get("ResourceStatus")
        if state not in _STATES:
            continue
        values.append(label + "=" + state)
        if state.endswith("FAILED") and event.get("ResourceStatusReason"):
            reason = " ".join(re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", str(event["ResourceStatusReason"])).split())[:400]
            values.append("reason=" + reason)
    if latest[1].get("ResourceStatus") == "CREATE_COMPLETE" and latest[0].get("ResourceStatus") in ("CREATE_IN_PROGRESS", "CREATE_COMPLETE"):
        values.append("EC2 instance created; desktop readiness unverified")
    elif latest[1].get("ResourceStatus") == "CREATE_IN_PROGRESS":
        values.append("EC2 allocation unconfirmed")
    if values:
        reporter.observed("cloudformation[" + stack_label(stack) + "]", "; ".join(values))


def checkpoint(label):
    """Record a fixed readiness label; None clears the previous result."""
    if reporter := _current.get():
        reporter.checked(label)


def activity(output):
    """Accept only the probe's fixed labels and bounded numeric metadata."""
    if reporter := _current.get():
        with reporter.lock:
            reporter.installation = None
            for line in output.splitlines():
                match = re.fullmatch(r"STUDIO_ACTIVITY ([a-z_]+) (res|nvidia|efs|studio) (-?\d{1,12}) (\d{1,12}) (-?\d{1,9})", line)
                if match and match[1] in _ACTIVITIES:
                    reporter.installation = (_ACTIVITIES[match[1]], match[2], *map(int, match.group(3, 4, 5)))


def observe(service, response):
    """Read only documented state fields; never log argv, tags or guest output."""
    reporter = _current.get()
    if reporter is None or not isinstance(response, dict):
        return
    values = []
    if service == "ssm":
        values = [response.get("Status"), response.get("Command", {}).get("Status")]
    elif service == "cloudformation":
        for item in response.get("Stacks", []):
            if item.get("StackStatus") in _STATES:
                target = item.get("StackId") or item.get("StackName")
                reporter.observed("cloudformation[" + stack_label(target) + "]" if target else service,
                                  item["StackStatus"])
    elif service == "ec2":
        values = [i.get("State", {}).get("Name") for r in response.get("Reservations", [])
                  for i in r.get("Instances", [])]
        values += [i.get("CurrentState", {}).get("Name")
                   for key in ("StartingInstances", "StoppingInstances", "TerminatingInstances")
                   for i in response.get(key, [])]
    for value in values:
        if isinstance(value, str) and value in _STATES:
            comment = response.get("Comment", response.get("Command", {}).get("Comment"))
            source = "readiness-probe" if service == "ssm" and comment == "Studio desktop readiness: no credentials" else service
            reporter.observed(source, value)
