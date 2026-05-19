const BASE_URL = 'http://localhost:8000'

function request(method, path, data, retry = true) {
  return new Promise((resolve, reject) => {
    wx.request({
      url: BASE_URL + path,
      method: method,
      data: data,
      header: { 'Content-Type': 'application/json' },
      success(res) {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data)
        } else if (res.statusCode === 401 && retry) {
          // token 过期，尝试刷新登录
          wx.login({
            success: (loginRes) => {
              if (!loginRes.code) {
                reject({ message: '登录已过期，请重新进入' })
                return
              }
              wx.request({
                url: BASE_URL + '/api/residents/login',
                method: 'POST',
                data: { code: loginRes.code },
                header: { 'Content-Type': 'application/json' },
                success(loginResult) {
                  if (loginResult.statusCode === 200 && loginResult.data.code === 0) {
                    const d = loginResult.data.data
                    wx.setStorageSync('loggedIn', true)
                    if (d.archive_no) wx.setStorageSync('archiveNo', d.archive_no)
                    if (d.name) wx.setStorageSync('name', d.name)
                    if (d.follow_up_count !== undefined) wx.setStorageSync('followUpCount', d.follow_up_count)
                    // 重试原请求
                    request(method, path, data, false).then(resolve).catch(reject)
                  } else {
                    // 刷新失败，清除登录状态，跳转欢迎页
                    wx.clearStorageSync()
                    wx.redirectTo({ url: '/pages/welcome/welcome' })
                    reject({ message: '登录已过期，请重新进入' })
                  }
                },
                fail() {
                  wx.clearStorageSync()
                  wx.redirectTo({ url: '/pages/welcome/welcome' })
                  reject({ message: '网络异常，请重试' })
                }
              })
            },
            fail() {
              reject({ message: '微信登录失败' })
            }
          })
        } else {
          reject(res.data)
        }
      },
      fail() {
        reject({ message: '网络请求失败，请检查网络连接' })
      }
    })
  })
}

export function registerResident(data) {
  return request('POST', '/api/residents/register', data)
}

export function login(code) {
  return request('POST', '/api/residents/login', { code })
}

export function getRecords(archiveNo) {
  return request('GET', `/api/residents/${archiveNo}/records`)
}

export function getProfile(archiveNo) {
  return request('GET', `/api/residents/${archiveNo}/profile`)
}

export function updateProfile(archiveNo, data) {
  return request('PUT', `/api/residents/${archiveNo}/profile`, data)
}

export function getQrcode(archiveNo) {
  return request('GET', `/api/residents/${archiveNo}/qrcode`)
}
