#!/usr/bin/env -S pixi exec --spec python=3.12 --spec cppyy --spec openmp=8 --spec numpy -- python 
import os
import sys
import time
import argparse

# Configure cppyy for OpenMP with LLVM/Clang compatibility
# Use -fopenmp=libomp to force LLVM OpenMP (compatible with cppyy's Clang)
# Add Clang's OpenMP header path to ensure it's found before GCC's incompatible headers
clang_omp_path = sys.prefix + "/lib/clang/8.0.1/include"
os.environ["EXTRA_CLING_ARGS"] = f"-fopenmp=libomp -O3 -I{clang_omp_path}"
#os.environ["CLING_REBUILD_PCH"] = "1"          # uncomment to force rebuilding PCH (only needed once)

import cppyy
import numpy as np

# Add library path and load OpenMP library
cppyy.add_library_path(os.environ['CONDA_PREFIX'] + '/lib')
cppyy.load_library('libomp.so')

cppyy.cppdef(r"""
#include <cmath>
#ifdef _OPENMP
  #include <omp.h>
#endif

static inline double heavy(double x) {
  double s = 0.0;
  for (int k = 1; k <= 800; ++k)        // tiny but "expensive-ish"
    s += std::sin(x*k) * std::cos(x/k);
  return s;
}

bool has_openmp() {
#ifdef _OPENMP
  return true;
#else
  return false;
#endif
}

int max_threads() {
#ifdef _OPENMP
  return omp_get_max_threads();
#else
  return 1;
#endif
}

// Serial version (no OpenMP)
void heavy_loop_serial(const double* in, double* out, int n) {
  for (int i = 0; i < n; ++i)
    out[i] = heavy(in[i]);
}

// Parallel version with OpenMP (if available)
void heavy_loop_parallel(const double* in, double* out, int n) {
#ifdef _OPENMP
  #pragma omp parallel for schedule(static)
#endif
  for (int i = 0; i < n; ++i)
    out[i] = heavy(in[i]);
}
""")

def run_benchmark(n_runs=3, size=200_000):
    """Run benchmark comparing serial and parallel execution."""
    print(f"\nRunning benchmark with array size {size:,} and {n_runs} iterations each")
    print("OpenMP available?", cppyy.gbl.has_openmp(), " | max threads:", cppyy.gbl.max_threads())
    
    # Prepare data
    x = np.linspace(0.0, 50.0, size, dtype=np.float64)
    y_serial = np.empty_like(x)
    y_parallel = np.empty_like(x)
    
    # Time serial version
    serial_times = []
    for i in range(n_runs):
        start = time.perf_counter()
        cppyy.gbl.heavy_loop_serial(x, y_serial, x.size)
        serial_times.append(time.perf_counter() - start)
    
    # Warmup JIT
    print("Warmup JIT for parallel version")
    cppyy.gbl.heavy_loop_parallel(x, y_serial, x.size)

    # Time parallel version
    parallel_times = []
    for i in range(n_runs):
        start = time.perf_counter()
        cppyy.gbl.heavy_loop_parallel(x, y_parallel, x.size)
        parallel_times.append(time.perf_counter() - start)
    
    # Verify results match
    if not np.allclose(y_serial, y_parallel):
        print("WARNING: Serial and parallel results differ!")
    
    # Print results
    serial_avg = np.mean(serial_times)
    parallel_avg = np.mean(parallel_times)
    speedup = serial_avg / parallel_avg
    
    print(f"\nResults:")
    print(f"Serial:   {serial_avg:.3f}s (avg), min: {min(serial_times):.3f}s, max: {max(serial_times):.3f}s")
    print(f"Parallel: {parallel_avg:.3f}s (avg), min: {min(parallel_times):.3f}s, max: {max(parallel_times):.3f}s")
    print(f"Speedup:  {speedup:.2f}x")
    print(f"\nFirst few results (serial): {y_serial[:5]}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="OpenMP benchmark comparing serial vs parallel execution")
    parser.add_argument("-n", "--n-runs", type=int, default=3, help="Number of runs for each version")
    parser.add_argument("-s", "--size", type=int, default=200_000, help="Size of the array to process")
    args = parser.parse_args()
    
    run_benchmark(args.n_runs, args.size)