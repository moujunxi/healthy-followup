import { login } from './utils/api'

App({
  globalData: {
    loginReady: false,
    archiveNo: '',
    name: '',
    hasProfile: false,
    followUpCount: 0,
    members: []
  },

  onLaunch() {
    const loggedIn = wx.getStorageSync('loggedIn')
    if (!loggedIn) {
      wx.redirectTo({ url: '/pages/welcome/welcome' })
      return
    }
    this.doLogin()
  },

  async doLogin() {
    try {
      const loginRes = await new Promise((resolve, reject) => {
        wx.login({ success: resolve, fail: reject })
      })
      if (!loginRes.code) return

      const result = await login(loginRes.code)
      if (result.code === 0 && result.data) {
        this.globalData.hasProfile = result.data.has_profile
        if (result.data.has_profile) {
          this.globalData.archiveNo = result.data.archive_no
          this.globalData.name = result.data.name
          this.globalData.followUpCount = result.data.follow_up_count || 0
          this.globalData.members = result.data.members || []
        }
      }
    } catch {
      // 静默失败
    } finally {
      this.globalData.loginReady = true
      const pages = getCurrentPages()
      if (pages.length > 0) {
        const page = pages[pages.length - 1]
        if (page.onLoginReady) page.onLoginReady()
      }
    }
  },

  switchMember(archiveNo) {
    const m = this.globalData.members.find(x => x.archive_no === archiveNo)
    if (m) {
      this.globalData.archiveNo = m.archive_no
      this.globalData.name = m.name
      this.globalData.followUpCount = m.follow_up_count
    }
  }
})
