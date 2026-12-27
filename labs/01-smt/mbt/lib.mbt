pub const EBADF : Int = 9
pub const EFAULT : Int = 14
pub const EINVAL : Int = 22

pub fn safe_bounds_check(
  offset : UInt64,
  length : UInt64,
  buf_size : UInt64,
) -> Bool
where {
  proof_require: length <= buf_size,
  proof_ensure: result => result == (offset <= buf_size - length),
} {
  offset <= buf_size - length
}

pub fn linux_signalfd_write(
  fd_ok : Bool,
  _ptr_ok : Bool,
  _count : UInt64,
) -> Int
where {
  proof_ensure: result => if !fd_ok {
    result == -EBADF
  } else {
    result == -EINVAL
  },
} {
  if !fd_ok {
    -EBADF
  } else {
    -EINVAL
  }
}

pub fn target_signalfd_write(
  fd_ok : Bool,
  ptr_ok : Bool,
  count : UInt64,
) -> Int {
  if !fd_ok {
    -EBADF
  } else if !ptr_ok && count > 0UL {
    -EFAULT
  } else {
    -EINVAL
  }
}
