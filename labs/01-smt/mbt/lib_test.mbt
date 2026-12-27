test "safe bounds check without wraparound" {
  assert_eq(@smt.safe_bounds_check(10UL, 5UL, 20UL), true)
  assert_eq(@smt.safe_bounds_check(16UL, 5UL, 20UL), false)
}

test "signalfd write priority difference" {
  assert_eq(@smt.linux_signalfd_write(true, false, 128UL), -@smt.EINVAL)
  assert_eq(@smt.target_signalfd_write(true, false, 128UL), -@smt.EFAULT)
  assert_eq(@smt.linux_signalfd_write(false, false, 128UL), -@smt.EBADF)
  assert_eq(@smt.target_signalfd_write(false, false, 128UL), -@smt.EBADF)
}
