"""What each step of these examples should give, recorded by
scripts/examples.py --record from a run in core and reviewed as a diff:
not hand-written."""

EXPECTED: dict = {'run-feedback': {'cities': {'status': 'completed',
                             'columns': ['city', 'n'],
                             'rows': [['SF', 1], ['NYC', 2], ['LA', 3]]},
                  'paris': {'status': 'invalid', 'columns': [], 'rows': []},
                  'greeted': {'status': 'completed',
                              'columns': ['greeted'],
                              'rows': [['hi SF'], ['hi NYC'], ['hi LA']]},
                  'boom': {'status': 'failed',
                           'columns': ['boom'],
                           'rows': [[10],
                                    [{'state': 'failed', 'why': 'ValueError: twos are not allowed'}],
                                    [30]]},
                  'caught': {'status': 'completed',
                             'columns': ['caught'],
                             'rows': [[10],
                                      [{'state': 'failed', 'why': 'ValueError: twos are not allowed'}],
                                      [30]]},
                  'caught_zero': {'status': 'completed',
                                  'columns': ['caught_zero'],
                                  'rows': [[10], [0], [30]]}}}
