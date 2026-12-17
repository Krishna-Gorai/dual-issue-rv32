PY := python3

.PHONY: test bench synth mutate clean

test:
	$(PY) tools/run.py test --random 200

bench:
	$(PY) tools/run.py bench

synth:
	$(PY) tools/run.py synth

mutate:
	$(PY) tools/mutate.py --random 30

clean:
	rm -rf build
