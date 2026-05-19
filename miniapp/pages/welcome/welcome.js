const { login } = require('../../utils/api')
const app = getApp()

Page({
  data: {
    loading: false
  },

  async doAuth() {
    if (this.data.loading) return
    this.setData({ loading: true })

    try {
      const loginRes = await new Promise((resolve, reject) => {
        wx.login({ success: resolve, fail: reject })
      })
      if (!loginRes.code) throw new Error('wx.login 失败')

      const result = await login(loginRes.code)

      if (result.code === 0 && result.data) {
        wx.setStorageSync('loggedIn', true)
        wx.setStorageSync('archiveNo', result.data.archive_no || '')
        wx.setStorageSync('name', result.data.name || '')
        wx.setStorageSync('followUpCount', result.data.follow_up_count || 0)

        app.globalData.hasProfile = result.data.has_profile
        if (result.data.has_profile) {
          app.globalData.archiveNo = result.data.archive_no
          app.globalData.name = result.data.name
          app.globalData.followUpCount = result.data.follow_up_count || 0
          app.globalData.members = result.data.members || []
        }
        app.globalData.loginReady = true

        wx.switchTab({ url: '/pages/home/home' })
      } else {
        throw new Error(result.message || '登录失败')
      }
    } catch (e) {
      wx.showToast({ title: '网络异常，请重试', icon: 'none' })
      this.setData({ loading: false })
    }
  }
})
