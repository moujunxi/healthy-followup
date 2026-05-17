const app = getApp()

Page({
  data: {
    loginReady: false,
    hasProfile: false,
    name: '',
    archiveNo: '',
    followUpCount: 0
  },

  onShow() {
    this.syncFromGlobal()
  },

  onLoginReady() {
    this.syncFromGlobal()
  },

  syncFromGlobal() {
    const g = app.globalData
    this.setData({
      loginReady: g.loginReady,
      hasProfile: g.hasProfile,
      name: g.name,
      archiveNo: g.archiveNo,
      followUpCount: g.followUpCount
    })
  },

  goRegister() {
    wx.navigateTo({ url: '/pages/register/register' })
  },

  goQrcode() {
    wx.navigateTo({ url: '/pages/qrcode/qrcode' })
  }
})
