Page({
  data: {
    archiveNo: ''
  },

  onLoad(options) {
    // QR码扫码进入时 scene 参数携带档案编号
    // 普通页面跳转时 archiveNo 携带档案编号
    this.setData({ archiveNo: options.scene || options.archiveNo || '' })
  }
})
