import { registerResident } from '../../utils/api'

const app = getApp()

const RELATIONS = ['本人', '配偶', '父亲', '母亲', '儿子', '女儿', '其他']

Page({
  data: {
    name: '',
    id_card: '',
    phone: '',
    hypertension: '0',
    diabetes: '0',
    submitting: false,
    forFamily: false,
    relation: '本人',
    relationList: RELATIONS,
    notes: ['']
  },

  onLoad(options) {
    if (options.forFamily === '1') {
      this.setData({ forFamily: true, relation: '配偶' })
    }
  },

  onInput(e) {
    const { field } = e.currentTarget.dataset
    this.setData({ [field]: e.detail.value })
  },

  onRadioChange(e) {
    const { field } = e.currentTarget.dataset
    this.setData({ [field]: e.detail.value })
  },

  onNoteInput(e) {
    const idx = e.currentTarget.dataset.index
    const notes = [...this.data.notes]
    notes[idx] = e.detail.value
    // 在最后一个格子输入内容时自动追加新空格子
    if (idx === notes.length - 1 && e.detail.value.trim()) {
      notes.push('')
    }
    this.setData({ notes })
  },

  onNoteBlur(e) {
    const idx = e.currentTarget.dataset.index
    // 失焦时清理中间的空格（保留最后一个空格子）
    const notes = this.data.notes.filter((v, i) => v.trim() || i === this.data.notes.length - 1)
    this.setData({ notes })
  },

  onRelationChange(e) {
    this.setData({ relation: RELATIONS[e.detail.value] })
  },

  toggleForFamily() {
    this.setData({ forFamily: !this.data.forFamily, relation: this.data.forFamily ? '本人' : '配偶' })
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
          const filledNotes = this.data.notes.filter(v => v.trim()).join('、')

          const res = await registerResident({
            name: this.data.name.trim(),
            id_card: this.data.id_card.toUpperCase(),
            phone: this.data.phone || null,
            hypertension: this.data.hypertension === '1',
            diabetes: this.data.diabetes === '1',
            notes: filledNotes || null,
            relation: this.data.forFamily ? this.data.relation : '本人',
            code: loginRes.code
          })

          if (res.code === 1) {
            wx.showToast({ title: res.message, icon: 'none', duration: 3000 })
            this.setData({ submitting: false })
            return
          }

          // 重新登录刷新 globalData
          await app.doLogin()
          wx.switchTab({ url: '/pages/home/home' })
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
