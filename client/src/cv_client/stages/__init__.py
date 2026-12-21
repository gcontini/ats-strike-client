"""A posting's states, and the folder each one is::

    incoming/    a new posting (a file) or a job folder        IncomingStrategy
    analyzed/    analysed; CHECK waits here, PENDING, for you  AnalyzedStrategy
    approved/    waiting for its CV                            ApprovedStrategy
    CV/<day>/, discarded/<day>/, error/<day>/                  final

The folder is the state, and nothing else is: no queue, no lock, nothing to
recover at startup. Each non-final folder has a :class:`.watcher.FolderWatcher`
on a thread of its own, handing every entry to its strategy, and each entry
is moved on by a rename. You answer on the main thread (:mod:`.approval`),
which writes ``approval_status.txt`` and leaves the move to the ``analyzed/``
watcher; in ``clipboard`` the same loop reads the clipboard (:mod:`.feed`).
A run that was stopped half-way picks up from the folders at the next start.
"""
