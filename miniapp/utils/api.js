const BASE_URL = 'http://localhost:8000'

function request(method, path, data) {
  return new Promise((resolve, reject) => {
    wx.request({
      url: BASE_URL + path,
      method: method,
      data: data,
      header: { 'Content-Type': 'application/json' },
      success(res) {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data)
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
