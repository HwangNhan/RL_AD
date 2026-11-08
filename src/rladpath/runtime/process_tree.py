"""Identity-checked view of the processes that belong to one job.

Popen returns the PID of the process it created. That is not always the process doing the work: in a Windows venv,
python.exe is a launcher that runs the real interpreter as a child. A job is therefore tracked as a tree:
  - the spawned process (Popen PID + its creation time),
  - every descendant seen while sampling, each keyed by (PID, creation time) so a reused PID is never mistaken for a member.

Memory is reported as the SUM over live members of each process's RSS / peak working set at the sampling instant.
That sum can double-count shared pages; it is a sampled guard measure, not the job's unique physical RAM.
Limits: a descendant that is created and exits between two samples is never seen; membership is sampled, not
enforced by the OS (no job object), so a process that re-parents itself away before the first sample is not tracked.
"""
from __future__ import annotations

import psutil

CREATE_TIME_TOLERANCE = 0.05  # seconds; both sides read the same OS creation timestamp

MEMORY_MEASURE = ('sampled sum over live job processes of max(RSS, peak working set) per process; may double-count '
                  'shared pages; not the unique physical RAM of the job')


class JobTree:
    def __init__(self, pid):
        root = psutil.Process(pid)
        self.root_pid = pid
        self.root_create_time = root.create_time()
        self._members = {pid: (self.root_create_time, root)}
        self._seen = {pid: {'pid': pid, 'ppid': _safe(root.ppid), 'create_time': self.root_create_time, 'name': _safe(root.name)}}

    # ---------- membership ----------
    def _same(self, pid, create_time):
        entry = self._members.get(pid)
        return entry is not None and create_time is not None and abs(entry[0] - create_time) <= CREATE_TIME_TOLERANCE

    def _verified(self, pid):
        """The live psutil.Process for a member, only if the PID still belongs to the process we recorded."""
        create_time, proc = self._members[pid]
        try:
            if proc.is_running() and abs(proc.create_time() - create_time) <= CREATE_TIME_TOLERANCE:
                return proc
        except psutil.Error:
            pass
        return None

    def refresh(self):
        """Add descendants of every live member (so children of an exited parent are still followed)."""
        for pid in list(self._members):
            proc = self._verified(pid)
            if proc is None:
                continue
            try:
                children = proc.children(recursive=True)
            except psutil.Error:
                continue
            for child in children:
                try:
                    created = child.create_time()
                except psutil.Error:
                    continue
                if created + CREATE_TIME_TOLERANCE < self.root_create_time:
                    continue  # older than the job: cannot be a descendant (guards against PID reuse)
                if child.pid in self._members and not self._same(child.pid, created):
                    continue
                if child.pid not in self._members:
                    self._members[child.pid] = (created, child)
                    self._seen[child.pid] = {'pid': child.pid, 'ppid': _safe(child.ppid), 'create_time': created,
                                             'name': _safe(child.name)}

    def contains(self, pid, create_time):
        return isinstance(pid, int) and self._same(pid, create_time)

    def is_child_of_member(self, pid, ppid, create_time):
        """A process that exited before it was sampled: accepted if its recorded parent is a member and it is younger."""
        if not isinstance(ppid, int) or not isinstance(create_time, (int, float)) or ppid not in self._members:
            return False
        return create_time + CREATE_TIME_TOLERANCE >= self._members[ppid][0]

    def members_seen(self):
        return [dict(v) for v in self._seen.values()]

    def alive(self):
        return [p for p in (self._verified(pid) for pid in list(self._members)) if p is not None]

    # ---------- measurement ----------
    def sample(self):
        """One memory sample over the job tree. A member that exits during the sample is counted as vanished (it holds
        no memory any more). A member whose memory cannot be read is counted as unmeasured; the sample is then
        incomplete and its total is a lower bound, never reported as complete."""
        self.refresh()
        rss = peak = measured = vanished = denied = 0
        for pid in list(self._members):
            proc = self._verified(pid)
            if proc is None:
                vanished += 1
                continue
            try:
                info = proc.memory_info()
            except psutil.NoSuchProcess:
                vanished += 1
                continue
            except psutil.Error:
                denied += 1
                continue
            measured += 1
            rss += info.rss
            peak += max(info.rss, getattr(info, 'peak_wset', info.rss))
        return {'rss_sum_bytes': rss, 'peak_sum_bytes': peak, 'processes_measured': measured,
                'processes_gone': vanished, 'processes_unmeasured': denied, 'complete': denied == 0}

    # ---------- stopping ----------
    def stop(self, grace_seconds=5.0):
        """Stop every live member (identity re-checked first), wait a bounded time, escalate to kill, confirm.
        Touches no process outside the tree."""
        self.refresh()
        targets = self.alive()
        record = {'requested': sorted(p.pid for p in targets), 'exited_after_terminate': [], 'killed': [], 'survivors': []}
        if not targets:
            return record
        for proc in targets:
            try:
                proc.terminate()
            except psutil.NoSuchProcess:
                pass
            except psutil.Error:
                pass
        gone, alive = psutil.wait_procs(targets, timeout=grace_seconds)
        record['exited_after_terminate'] = sorted(p.pid for p in gone)
        for proc in alive:
            try:
                proc.kill()
                record['killed'].append(proc.pid)
            except psutil.NoSuchProcess:
                pass
            except psutil.Error:
                pass
        _, still = psutil.wait_procs(alive, timeout=grace_seconds)
        self.refresh()  # anything spawned during the stop
        late = [p for p in self.alive() if p.pid not in record['requested']]
        for proc in late:
            try:
                proc.kill()
                record['killed'].append(proc.pid)
            except psutil.Error:
                pass
        _, late_still = psutil.wait_procs(late, timeout=grace_seconds)
        record['survivors'] = sorted({p.pid for p in [*still, *late_still] if _running(p)})
        record['killed'].sort()
        return record


def _safe(getter):
    try:
        return getter()
    except psutil.Error:
        return None


def _running(proc):
    try:
        return proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE
    except psutil.Error:
        return False
