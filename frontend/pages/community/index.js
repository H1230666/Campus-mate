const { requestAsUser } = require('../../utils/api')
const labels = { recruiting:'招募中', full:'已满', finished:'已结束', canceled:'已取消' }
function local(value) {
  const d = new Date(value)
  const pad = n => ('0' + n).slice(-2)
  return d.getFullYear() + '-' + pad(d.getMonth()+1) + '-' + pad(d.getDate()) + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes())
}
Page({
  data: { tabs:['我发布的','我参加的','历史活动','我的评价'], tab:0, items:[], loading:true,
    text:'', stars:0, rating:false, options:[1,2,3,4,5], saving:false, error:'' },
  onLoad(q) {
    const id = Number(q.id) || 0
    const recommend = q.mode === 'recommend'
    this.setData({ id, recommend })
    wx.setNavigationBarTitle({title:id?'活动交流与评价':recommend?'兴趣推荐':'我的活动'})
  },
  onShow() { this.load() },
  onPullDownRefresh() { this.load().finally(()=>wx.stopPullDownRefresh()) },
  async load() {
    const {id,recommend} = this.data
    const seq = this.seq = (this.seq || 0) + 1
    this.setData({error:''})
    try {
      const data = await requestAsUser(id ? '/api/community/'+id+'/posts' : '/api/community/events', id?{}:{recommend:recommend?1:0})
      if (seq !== this.seq) return
      this.rows = data.items.map(v=>Object.assign({},v,{date:local(v.time),label:labels[v.status],match:(v.hits||[]).join('、'),score:'★★★★★'.slice(0,v.stars||0)}))
      this.setData({title:data.title||'',status:data.status||'',canReview:!!data.canReview,tags:(data.tags||[]).join('、')})
      this.filter()
    } catch(e) {
      this.rows=[]
      this.setData({items:[],error:(e.data||{}).msg || '无法读取活动，请检查登录状态或网络'})
    } finally { if(seq===this.seq)this.setData({loading:false}) }
  },
  filter() {
    const {id,recommend,tab}=this.data
    const items=(this.rows||[]).filter(v=>id||recommend||[v.owner,!v.owner,['finished','canceled'].includes(v.status),!!v.review][tab])
    this.setData({items})
  },
  select(e) { this.setData({ tab:Number(e.currentTarget.dataset.index) }); this.filter() },
  edit(e) {this.setData({text:e.detail.value})},
  rate(e) {this.setData({stars:Number(e.currentTarget.dataset.value)})},
  toggle() {this.setData({rating:!this.data.rating,stars:0})},
  async submit() {
    const {id,text,stars,rating,saving}=this.data
    if(saving)return
    if(!text.trim() || (rating&&!stars))return wx.showToast({title:rating?'请填写星级和评价':'请输入留言',icon:'none'})
    this.setData({saving:true})
    try {
      await requestAsUser('/api/community/'+id+'/posts',{text:text.trim(),stars:rating?stars:null},{method:'POST'})
      this.setData({text:'',stars:0,rating:false})
      wx.showToast({title:rating?'评价已提交':'留言已发送'})
      await this.load()
    } catch(e) {wx.showToast({title:(e.data||{}).msg||'提交失败，请刷新重试',icon:'none'})}
    finally {this.setData({saving:false})}
  }
})
