const test=require('node:test')
const assert=require('node:assert/strict')
let page, writes=[]
global.Page=p=>{page=p;p.setData=o=>Object.assign(p.data,o)}
global.wx={setNavigationBarTitle(){},showToast(){}}
const api=require.resolve('../utils/api')
require.cache[api]={exports:{requestAsUser:async(url,data,opts)=>{
  if(opts){writes.push(data);return {}}
  if(url.endsWith('posts'))return {items:[],canReview:false}
  return {items:[{id:1,owner:true,status:'recruiting'},{id:2,owner:false,status:'finished',review:{stars:5}}]}
}}}
require('../pages/community/index')
test('我的活动按发起、参与、历史、评价分类',async()=>{
 page.onLoad({});await page.load()
 for(let i=0;i<4;i++){page.select({currentTarget:{dataset:{index:i}}});assert.deepEqual(page.data.items.map(x=>x.id),[i?2:1])}
})
test('评价必选星级，成功后清空表单',async()=>{
 page.onLoad({id:2});page.setData({rating:true,text:'不错'})
 await page.submit();assert.equal(writes.length,0)
 page.setData({stars:5});await page.submit()
 assert.deepEqual(writes,[{text:'不错',stars:5}]);assert.equal(page.data.text,'')
})
