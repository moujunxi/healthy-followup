import { getQrcode } from '../../utils/api'

const BASE_URL = 'http://localhost:8000'

Page({
  data: {
    archiveNo: '',
    qrcodeUrl: '',
    loading: true
  },

  onLoad(options) {
    const archiveNo = options.archiveNo || ''
    this.setData({ archiveNo })
    if (archiveNo) {
      this.fetchQrcode(archiveNo)
    }
  },

  async fetchQrcode(archiveNo) {
    try {
      const res = await getQrcode(archiveNo)
      this.setData({
        qrcodeUrl: BASE_URL + res.data.qrcode_url,
        loading: false
      })
    } catch {
      wx.showToast({ title: '获取二维码失败', icon: 'none' })
      this.setData({ loading: false })
    }
  },

  onSaveImage() {
    if (!this.data.qrcodeUrl) return
    wx.showLoading({ title: '保存中...' })
    wx.downloadFile({
      url: this.data.qrcodeUrl,
      success: (downloadRes) => {
        wx.saveImageToPhotosAlbum({
          filePath: downloadRes.tempFilePath,
          success: () => {
            wx.hideLoading()
            wx.showToast({ title: '已保存到相册', icon: 'success' })
          },
          fail: () => {
            wx.hideLoading()
            wx.showToast({ title: '保存失败，请授权相册权限', icon: 'none' })
          }
        })
      },
      fail: () => {
        wx.hideLoading()
        wx.showToast({ title: '下载图片失败', icon: 'none' })
      }
    })
  }
})
