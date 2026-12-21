"""What each step of these examples should give, recorded by
scripts/examples.py --record from a run in core and reviewed as a diff:
not hand-written."""

EXPECTED: dict = {'resource-kinds': {'cities': {'status': 'completed', 'columns': ['city'], 'rows': [['SF'], ['NYC'], ['LA']]},
                    'regions': {'status': 'completed',
                                'columns': ['regions'],
                                'rows': [['west'], ['east'], ['west']]},
                    'temps': {'status': 'completed', 'columns': ['temps'], 'rows': [[13.0], [19.0], [16.0]]},
                    'paths': {'status': 'completed',
                              'columns': ['path'],
                              'rows': [['readme.txt'], ['todo.txt']]},
                    'texts': {'status': 'completed',
                              'columns': ['texts'],
                              'rows': [['hello'], ['load, refresh, clear']]},
                    'sizes': {'status': 'completed', 'columns': ['sizes'], 'rows': [[5], [20]]},
                    'numbers': {'status': 'completed', 'columns': ['x'], 'rows': [[1], [2], [3]]},
                    'squares': {'status': 'completed', 'columns': ['squares'], 'rows': [[1], [4], [9]]},
                    'pool_info': {'status': 'completed',
                                  'columns': ['pool_info'],
                                  'rows': [['pool: 2 workers']]},
                    'answer': {'status': 'completed', 'columns': ['answer'], 'rows': [['[echo-1] HELLO']]},
                    'policy': {'status': 'completed', 'columns': ['policy'], 'rows': [['read only']]}}}
