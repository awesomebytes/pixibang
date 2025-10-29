#!/usr/bin/env -S pixi exec --spec python --spec cppyy --spec openmp=8 --spec numpy -- python
import os, sys, time
import numpy as np

# Configure cppyy for OpenMP
clang_omp_path = sys.prefix + "/lib/clang/8.0.1/include"
os.environ["EXTRA_CLING_ARGS"] = f"-fopenmp=libomp -O3 -I{clang_omp_path}"

import cppyy
cppyy.add_library_path(os.environ['CONDA_PREFIX'] + '/lib')
cppyy.load_library('libomp.so')

# Define C++ code with and without OpenMP
cppyy.cppdef(r"""
#include <cmath>
#include <omp.h>

void serial_compute(const double* in, double* out, int n) {
  for (int i = 0; i < n; ++i) {
    double s = 0.0;
    for (int k = 1; k <= 1000; ++k)
      s += std::sin(in[i] * k);
    out[i] = s;
  }
}
void parallel_compute(const double* in, double* out, int n) {
  #pragma omp parallel for
  for (int i = 0; i < n; ++i) {
    double s = 0.0;
    for (int k = 1; k <= 1000; ++k)
      s += std::sin(in[i] * k);
    out[i] = s;
  }
}
int get_num_threads() { return omp_get_max_threads(); }
""")

# Benchmark both versions
size = 200_000
print(f"OpenMP threads: {cppyy.gbl.get_num_threads()}")

x = np.linspace(0.0, 10.0, size)
y = np.empty_like(x)

# Serial version
start = time.perf_counter()
cppyy.gbl.serial_compute(x, y, size)
serial_time = time.perf_counter() - start

# Parallel version
start = time.perf_counter()
cppyy.gbl.parallel_compute(x, y, size)
parallel_time = time.perf_counter() - start

print(f"\nSerial:   {serial_time:.3f}s")
print(f"Parallel: {parallel_time:.3f}s")
print(f"Speedup:  {serial_time/parallel_time:.2f}x")
print(f"\nResult sample: {y[:3]}")

