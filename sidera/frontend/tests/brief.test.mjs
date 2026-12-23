import {test} from 'node:test'
import assert from 'node:assert/strict'
import {brief} from '../src/brief.ts'

test('use the wire headline and prioritize concrete changes over background',()=>{
 const title='【市场对OpenAI偿债能力担忧加剧 贷款机构收紧融资条件】金十数据12月20日讯，据英国金融时报，贷款机构提高融资门槛，这使得该公司在为算力投资进行融资时变得更加困难'
 const source=title+'。据多名知情人士透露，OpenAI在寻求以芯片作为抵押获得融资时，尤其面临贷款机构提出的更高要求。以芯片作为抵押融资，正成为行业趋势。贷款条件趋严，包括缩短贷款期限，这凸显出一个趋势：投资者更谨慎。'
 const b=brief(title,source)
 assert.equal(b.heading,'市场对OpenAI偿债能力担忧加剧，贷款机构收紧融资条件')
 assert.equal(b.lines.length,3)
 assert.match(b.lines[1],/缩短贷款期限/)
 assert.equal(b.full,source)
 assert.ok(b.expand)
})
test('leave short news intact and do not duplicate the headline',()=>{
 assert.deepEqual(brief('公司尚未决定是否裁员','公司尚未决定是否裁员。').lines,[])
 assert.equal(brief('财联社12月20日电，公司计划增资','').heading,'公司计划增资')
})
