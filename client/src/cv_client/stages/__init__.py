"""A posting's stages, and the folder each one lives in.

    1. analysis              --in (where clipboard drops what you copy), or the file named to submit
    2. waiting for approval  working/       PENDING: watch's should_apply CHECK, every posting submit asks about
    3. waiting for the CV    working/       watch: should_apply YES; any mode: approved
    4. done                  CV/            generated (or re-rendered)
                             discarded/     should_apply NO (watch), or you said no
                             error/         not a posting, or a call failed

All three modes run on these. ``watch`` reads its inbox on a thread
(:mod:`.inbox`), asks you on the main thread (:mod:`.approval`) and writes
CVs on a thread of their own (:mod:`.generation`), so a CV is written while
you read the next posting. ``clipboard`` is ``watch`` with one more thread,
which drops each posting you copy into the inbox (:mod:`.listener`).
``submit`` analyses and asks once (:mod:`.intake`), and writes its CV on the
main thread.

Every move between stages is made by :class:`.working.WorkingProcessor`,
under one lock, and a folder goes where its own files say
(:func:`.jobfolder.route`) — so a folder left behind by a crash, or dropped
back into ``--in`` from ``error/``, picks up exactly where it stopped.
"""
