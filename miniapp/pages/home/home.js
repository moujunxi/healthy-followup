const app = getApp()

Page({
  data: {
    loginReady: false,
    hasProfile: false,
    name: '',
    archiveNo: '',
    followUpCount: 0,
    members: [],
    showSwitch: false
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
      followUpCount: g.followUpCount,
      members: g.members || [],
      showSwitch: (g.members || []).length > 1
    })
  },

  goRegister() {
    wx.navigateTo({ url: '/pages/register/register' })
  },

  goAddFamily() {
    wx.navigateTo({ url: '/pages/register/register?forFamily=1' })
  },

  goQrcode() {
    wx.navigateTo({ url: '/pages/qrcode/qrcode' })
  },

  showMemberSheet() {
    const members = this.data.members
    if (!members.length) return
    const items = members.map(m => m.name + '（' + (m.relation || '本人') + '）')
    wx.showActionSheet({
      itemList: items,
      success: (res) => {
        const m = members[res.tapIndex]
        app.switchMember(m.archive_no)
        this.syncFromGlobal()
        wx.showToast({ title: '已切换到 ' + m.name, icon: 'success' })
      }
    })
  }
})
