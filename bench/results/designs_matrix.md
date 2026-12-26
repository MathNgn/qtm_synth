# Design by target matrix

Command: `python bench/designs/run_matrix.py --repeats 3 --timeout 60`

116 of 116 runs certified with the right answer.

| design | parameters | target | certified | mode | checks | qubits | logical gates | two-qubit | depth | median s |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|
| ghz | `{"n": 5}` | line | 3/3 | whole | 4 | 5 | 5 | 4 | 7 | 0.53 |
| ghz | `{"n": 5}` | grid | 3/3 | whole | 4 | 5 | 5 | 4 | 7 | 0.53 |
| ghz | `{"n": 5}` | heavy_hex | 3/3 | whole | 4 | 5 | 5 | 7 | 10 | 0.53 |
| ghz | `{"n": 5}` | full | 3/3 | whole | 4 | 5 | 5 | 4 | 7 | 0.52 |
| ghz | `{"n": 12}` | line | 3/3 | whole | 4 | 12 | 12 | 11 | 14 | 0.54 |
| ghz | `{"n": 12}` | grid | 3/3 | whole | 4 | 12 | 12 | 11 | 14 | 0.54 |
| ghz | `{"n": 12}` | heavy_hex | 3/3 | whole | 4 | 12 | 12 | 16 | 33 | 0.56 |
| ghz | `{"n": 12}` | full | 3/3 | whole | 4 | 12 | 12 | 11 | 14 | 0.54 |
| qpe | `{"precision": 5}` | line | 3/3 | whole | 4 | 6 | 25 | 43 | 65 | 0.62 |
| qpe | `{"precision": 5}` | grid | 3/3 | whole | 4 | 6 | 25 | 41 | 64 | 0.63 |
| qpe | `{"precision": 5}` | heavy_hex | 3/3 | whole | 4 | 6 | 25 | 47 | 69 | 0.60 |
| qpe | `{"precision": 5}` | full | 3/3 | whole | 4 | 6 | 25 | 27 | 36 | 0.59 |
| qpe | `{"precision": 8, "phase": 0.3333333333333333}` | line | 3/3 | whole | 4 | 9 | 53 | 126 | 119 | 1.24 |
| qpe | `{"precision": 8, "phase": 0.3333333333333333}` | grid | 3/3 | whole | 4 | 9 | 53 | 112 | 107 | 0.98 |
| qpe | `{"precision": 8, "phase": 0.3333333333333333}` | heavy_hex | 3/3 | whole | 4 | 9 | 53 | 123 | 135 | 1.08 |
| qpe | `{"precision": 8, "phase": 0.3333333333333333}` | full | 3/3 | whole | 4 | 9 | 53 | 72 | 63 | 0.88 |
| qaoa | `{"graph": "ring", "n": 4, "p": 1}` | line | 3/3 | whole | 4 | 4 | 12 | 12 | 27 | 0.56 |
| qaoa | `{"graph": "ring", "n": 4, "p": 1}` | grid | 3/3 | whole | 4 | 4 | 12 | 8 | 20 | 0.57 |
| qaoa | `{"graph": "ring", "n": 4, "p": 1}` | heavy_hex | 3/3 | whole | 4 | 4 | 12 | 11 | 28 | 0.57 |
| qaoa | `{"graph": "ring", "n": 4, "p": 1}` | full | 3/3 | whole | 4 | 4 | 12 | 8 | 20 | 0.54 |
| qaoa | `{"graph": "complete", "n": 5, "p": 2}` | line | 3/3 | whole | 4 | 5 | 35 | 69 | 103 | 0.69 |
| qaoa | `{"graph": "complete", "n": 5, "p": 2}` | grid | 3/3 | whole | 4 | 5 | 35 | 58 | 91 | 0.68 |
| qaoa | `{"graph": "complete", "n": 5, "p": 2}` | heavy_hex | 3/3 | whole | 4 | 5 | 35 | 62 | 100 | 0.68 |
| qaoa | `{"graph": "complete", "n": 5, "p": 2}` | full | 3/3 | whole | 4 | 5 | 35 | 40 | 49 | 0.62 |
| grover | `{"n": 3}` | line | 3/3 | whole | 4 | 3 | 39 | 39 | 100 | 0.70 |
| grover | `{"n": 3}` | grid | 3/3 | whole | 4 | 3 | 39 | 39 | 100 | 0.68 |
| grover | `{"n": 3}` | heavy_hex | 3/3 | whole | 4 | 3 | 39 | 39 | 100 | 0.66 |
| grover | `{"n": 3}` | full | 3/3 | whole | 4 | 3 | 39 | 24 | 55 | 0.65 |
| grover | `{"n": 5, "marked": ["10110", "00011"]}` | line | 3/3 | whole | 4 | 5 | 185 | 343 | 558 | 1.37 |
| grover | `{"n": 5, "marked": ["10110", "00011"]}` | grid | 3/3 | whole | 4 | 5 | 185 | 272 | 453 | 1.25 |
| grover | `{"n": 5, "marked": ["10110", "00011"]}` | heavy_hex | 3/3 | whole | 4 | 5 | 185 | 255 | 508 | 1.28 |
| grover | `{"n": 5, "marked": ["10110", "00011"]}` | full | 3/3 | whole | 4 | 5 | 185 | 174 | 326 | 1.14 |
| shor | `{"N": 15}` | line | 3/3 | whole | 4 | 12 | 71 | 511 | 788 | 2.43 |
| shor | `{"N": 15}` | grid | 3/3 | whole | 4 | 12 | 71 | 412 | 644 | 2.79 |
| shor | `{"N": 15}` | heavy_hex | 3/3 | whole | 4 | 12 | 71 | 438 | 694 | 2.29 |
| shor | `{"N": 15}` | full | 3/3 | whole | 4 | 12 | 71 | 254 | 429 | 1.48 |
| shor | `{"N": 15, "arith": "qft_adder"}` | line | 1/1 | blocks | 112 | 14 | 1527 | 6857 | 7953 | 20.89 |
| shor | `{"N": 15, "arith": "qft_adder"}` | grid | 1/1 | blocks | 112 | 14 | 1527 | 4905 | 6725 | 17.39 |
| shor | `{"N": 15, "arith": "qft_adder"}` | heavy_hex | 1/1 | blocks | 112 | 14 | 1527 | 5969 | 7589 | 20.23 |
| shor | `{"N": 15, "arith": "qft_adder"}` | full | 1/1 | blocks | 112 | 14 | 1527 | 2872 | 3788 | 10.57 |
| shor | `{"N": 21}` | line | 1/1 | blocks | 48 | 15 | 540 | 20965 | 33542 | 40.08 |
| shor | `{"N": 21}` | grid | 1/1 | blocks | 48 | 15 | 540 | 13433 | 24776 | 30.90 |
| shor | `{"N": 21}` | heavy_hex | 1/1 | blocks | 48 | 15 | 540 | 17521 | 29141 | 35.71 |
| shor | `{"N": 21}` | full | 1/1 | blocks | 48 | 15 | 540 | 7828 | 18784 | 19.86 |
