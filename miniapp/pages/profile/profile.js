const app = getApp()
import { getProfile, getRecords } from '../../utils/api'

Page({
  data: {
    name: '',
    archiveNo: '',
    height: '',
    weight: '',
    hypertension: false,
    diabetes: false,
    coronary_heart_disease: false,
    stroke: false,
    copd: false,
    chronic_kidney_disease: false,
    followUpCount: 0,
    lastFollowUpDate: '',
    records: [],
    loading: true,
    memberCount: 0
  },

  onShow() {
    const g = app.globalData
    this.setData({ memberCount: (g.members || []).length })
    if (g.archiveNo) {
      this.loadAll(g.archiveNo)
    }
  },

  onPullDownRefresh() {
    const g = app.globalData
    if (g.archiveNo) {
      this.loadAll(g.archiveNo).then(() => {
        wx.stopPullDownRefresh()
      })
    }
  },

  async loadAll(archiveNo) {
    this.setData({ loading: true })
    try {
      const [profileRes, recordsRes] = await Promise.all([
        getProfile(archiveNo),
        getRecords(archiveNo)
      ])
      const p = profileRes.data
      this.setData({
        name: p.name,
        archiveNo: p.archive_no,
        height: p.height ? p.height.toFixed(1) + ' cm' : '未填写',
        weight: p.weight ? p.weight.toFixed(1) + ' kg' : '未填写',
        hypertension: p.hypertension,
        diabetes: p.diabetes,
        coronary_heart_disease: p.coronary_heart_disease,
        stroke: p.stroke,
        copd: p.copd,
        chronic_kidney_disease: p.chronic_kidney_disease,
        followUpCount: p.follow_up_count || 0,
        lastFollowUpDate: p.last_follow_up_date || '暂无',
        records: recordsRes.data.records || [],
        loading: false
      })
    } catch {
      wx.showToast({ title: '加载失败', icon: 'none' })
      this.setData({ loading: false })
    }
  },

  goQrcode() {
    wx.navigateTo({ url: '/pages/qrcode/qrcode' })
  },

  goEditProfile() {
    wx.navigateTo({ url: '/pages/edit-profile/edit-profile' })
  },

  showMemberSheet() {
    const members = getApp().globalData.members || []
    const items = members.map(m => m.name + '（' + m.relation + '）')
    wx.showActionSheet({
      itemList: items,
      success: (res) => {
        const m = members[res.tapIndex]
        getApp().switchMember(m.archive_no)
        this.onShow()
        wx.showToast({ title: '已切换到 ' + m.name, icon: 'success' })
      }
    })
  }
})
