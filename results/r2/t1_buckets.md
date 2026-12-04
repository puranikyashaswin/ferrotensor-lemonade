### simple (n=400)

| bucket | base | adapter | merged |
|---|---|---|---|
| no_call | 4 | 8 | 7 |
| same_repeated | 0 | 0 | 0 |
| too_few | 0 | 0 | 0 |
| too_many | 0 | 0 | 0 |
| wrong_function | 0 | 1 | 1 |
| wrong_args | 86 | 95 | 96 |
| correct | 310 | 296 | 296 |

adapter: 13 rows fixed against base; 27 rows broken: no_call 5, same_repeated 0, too_few 0, too_many 0, wrong_function 1, wrong_args 21

merged: 14 rows fixed against base; 28 rows broken: no_call 4, same_repeated 0, too_few 0, too_many 0, wrong_function 1, wrong_args 23

### multiple (n=200)

| bucket | base | adapter | merged |
|---|---|---|---|
| no_call | 1 | 6 | 5 |
| same_repeated | 0 | 0 | 0 |
| too_few | 0 | 0 | 0 |
| too_many | 0 | 0 | 0 |
| wrong_function | 3 | 6 | 4 |
| wrong_args | 44 | 42 | 41 |
| correct | 152 | 146 | 150 |

adapter: 8 rows fixed against base; 14 rows broken: no_call 3, same_repeated 0, too_few 0, too_many 0, wrong_function 2, wrong_args 9

merged: 9 rows fixed against base; 11 rows broken: no_call 2, same_repeated 0, too_few 0, too_many 0, wrong_function 0, wrong_args 9

### parallel (n=200)

| bucket | base | adapter | merged |
|---|---|---|---|
| no_call | 3 | 8 | 4 |
| same_repeated | 0 | 0 | 0 |
| too_few | 74 | 46 | 39 |
| too_many | 6 | 5 | 9 |
| wrong_function | 0 | 0 | 0 |
| wrong_args | 47 | 51 | 45 |
| correct | 70 | 90 | 103 |

adapter: 30 rows fixed against base; 10 rows broken: no_call 1, same_repeated 0, too_few 2, too_many 0, wrong_function 0, wrong_args 7

merged: 40 rows fixed against base; 7 rows broken: no_call 0, same_repeated 0, too_few 0, too_many 0, wrong_function 0, wrong_args 7

### parallel_multiple (n=200)

| bucket | base | adapter | merged |
|---|---|---|---|
| no_call | 0 | 2 | 1 |
| same_repeated | 9 | 10 | 7 |
| too_few | 27 | 72 | 61 |
| too_many | 14 | 3 | 8 |
| wrong_function | 10 | 4 | 5 |
| wrong_args | 52 | 43 | 45 |
| correct | 88 | 66 | 73 |

adapter: 11 rows fixed against base; 33 rows broken: no_call 0, same_repeated 5, too_few 22, too_many 0, wrong_function 0, wrong_args 6

merged: 17 rows fixed against base; 32 rows broken: no_call 0, same_repeated 4, too_few 19, too_many 0, wrong_function 2, wrong_args 7

