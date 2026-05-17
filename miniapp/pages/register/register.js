import { registerResident, login } from '../../utils/api'

const app = getApp()

Page({
  data: {
    name: '',
    id_card: '',
    phone: '',
    height: '',
    weight: '',
    hypertension: '0',
    diabetes: '0',
    submitting: false
  },

  onInput(e) {
    const { field } = e.currentTarget.dataset
    this.setData({ [field]: e.detail.value })
  },

  onRadioChange(e) {
    const { field } = e.currentTarget.dataset
    this.setData({ [field]: e.detail.value })
  },

  validate() {
    const { name, id_card, phone } = this.data
    if (!name.trim()) {
      wx.showToast({ title: '请输入姓名', icon: 'none' })
      return false
    }
    if (!/^\d{17}[\dXx]$/.test(id_card)) {
      wx.showToast({ title: '身份证号格式不正确', icon: 'none' })
      return false
    }
    if (phone && !/^\d{11}$/.test(phone)) {
      wx.showToast({ title: '手机号必须为11位数字', icon: 'none' })
      return false
    }
    return true
  },

  onSubmit() {
    if (!this.validate()) return

    this.setData({ submitting: true })

    wx.login({
      success: async (loginRes) => {
        if (!loginRes.code) {
          wx.showToast({ title: '微信登录失败', icon: 'none' })
          this.setData({ submitting: false })
          return
        }

        try {
          const res = await registerResident({
            name: this.data.name.trim(),
            id_card: this.data.id_card.toUpperCase(),
            phone: this.data.phone || null,
            height: this.data.height ? parseFloat(this.data.height) : null,
            weight: this.data.weight ? parseFloat(this.data.weight) : null,
            hypertension: this.data.hypertension === '1',
            diabetes: this.data.diabetes === '1',
            code: loginRes.code
          })

          if (res.code === 1) {
            wx.showToast({ title: res.message, icon: 'none', duration: 3000 })
            this.setData({ submitting: false })
            return
          }

          // 重新登录刷新 globalData
          wx.login({
            success: async (reLoginRes) => {
              if (reLoginRes.code) {
                try {
                  const loginResult = await login(reLoginRes.code)
                  if (loginResult.code === 0 && loginResult.data) {
                    app.globalData.hasProfile = loginResult.data.has_profile
                    if (loginResult.data.has_profile) {
                      app.globalData.archiveNo = loginResult.data.archive_no
                      app.globalData.name = loginResult.data.name
                      app.globalData.followUpCount = loginResult.data.follow_up_count || 0
                    }
                  }
                } catch {}
              }
              wx.switchTab({ url: '/pages/home/home' })
            }
          })
        } catch (err) {
          console.error('建档失败:', JSON.stringify(err))
          let msg = '提交失败'
          if (err && err.message) msg = err.message
          else if (err && err.detail) {
            msg = typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail)
          }
          wx.showToast({ title: msg, icon: 'none', duration: 3000 })
        } finally {
          this.setData({ submitting: false })
        }
      },
      fail: () => {
        wx.showToast({ title: '微信登录失败', icon: 'none' })
        this.setData({ submitting: false })
      }
    })
  }
})
