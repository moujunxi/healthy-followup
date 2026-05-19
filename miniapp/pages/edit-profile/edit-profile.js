const app = getApp()
import { getProfile, updateProfile } from '../../utils/api'

Page({
  data: {
    archiveNo: '',
    hypertension: '0',
    diabetes: '0',
    coronary_heart_disease: '0',
    stroke: '0',
    copd: '0',
    chronic_kidney_disease: '0',
    notes: [''],
    loading: true,
    submitting: false
  },

  onLoad() {
    const archiveNo = app.globalData.archiveNo
    if (!archiveNo) return
    this.setData({ archiveNo })
    this.loadProfile(archiveNo)
  },

  async loadProfile(archiveNo) {
    try {
      const res = await getProfile(archiveNo)
      const p = res.data
      const existingNotes = p.notes ? p.notes.split('、').filter(Boolean) : ['']
      if (existingNotes[existingNotes.length - 1] !== '') existingNotes.push('')
      this.setData({
        hypertension: p.hypertension ? '1' : '0',
        diabetes: p.diabetes ? '1' : '0',
        coronary_heart_disease: p.coronary_heart_disease ? '1' : '0',
        stroke: p.stroke ? '1' : '0',
        copd: p.copd ? '1' : '0',
        chronic_kidney_disease: p.chronic_kidney_disease ? '1' : '0',
        notes: existingNotes,
        loading: false
      })
    } catch {
      wx.showToast({ title: '加载失败', icon: 'none' })
      this.setData({ loading: false })
    }
  },

  onRadioChange(e) {
    const { field } = e.currentTarget.dataset
    this.setData({ [field]: e.detail.value })
  },

  onNoteInput(e) {
    const idx = e.currentTarget.dataset.index
    const notes = [...this.data.notes]
    notes[idx] = e.detail.value
    if (idx === notes.length - 1 && e.detail.value.trim()) {
      notes.push('')
    }
    this.setData({ notes })
  },

  onNoteBlur() {
    const notes = this.data.notes.filter((v, i) => v.trim() || i === this.data.notes.length - 1)
    this.setData({ notes })
  },

  async onSubmit() {
    this.setData({ submitting: true })
    const filledNotes = this.data.notes.filter(v => v.trim()).join('、')
    try {
      await updateProfile(this.data.archiveNo, {
        hypertension: this.data.hypertension === '1',
        diabetes: this.data.diabetes === '1',
        coronary_heart_disease: this.data.coronary_heart_disease === '1',
        stroke: this.data.stroke === '1',
        copd: this.data.copd === '1',
        chronic_kidney_disease: this.data.chronic_kidney_disease === '1',
        notes: filledNotes || null
      })
      wx.showToast({ title: '保存成功', icon: 'success' })
      setTimeout(() => wx.navigateBack(), 1000)
    } catch (err) {
      console.error('保存失败:', JSON.stringify(err))
      const msg = (err && err.detail) || (err && err.message) || '保存失败'
      wx.showToast({ title: typeof msg === 'string' ? msg : JSON.stringify(msg), icon: 'none', duration: 3000 })
    } finally {
      this.setData({ submitting: false })
    }
  }
})
