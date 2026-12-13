# Interview script (15 minutes)

For the founder. Customer-facing wording is in Vietnamese; each question has an English gloss
so judges can read what was asked.

How to ask, in short:

- Ask about **what they did last month**, not what they would do. "How many receipts did you
  key last month?" is useful. "Would you use a tool that…?" is not.
- **Do not pitch until section 5.** If they ask what we sell, answer in one sentence and come
  back to their work.
- Write down **numbers and their words**, not your interpretation. Quote them where you can.
- If they say "it's fine, not a problem", ask what they did the last time it went wrong. If
  there is no last time, it is not a problem for them, and that is a valid result.
- End on time. Ask for one concrete next step (section 6).

Fill in [notes-template.md](notes-template.md) during or right after the call.

## 0. Opening (1 minute)

> Cảm ơn anh/chị đã dành 15 phút. Em đang tìm hiểu cách các công ty [kế toán dịch vụ /
> logistics] xử lý chứng từ giấy và PDF không có XML. Em không bán gì trong buổi này, em chỉ
> muốn hiểu công việc thực tế. Em xin phép ghi chép lại; em sẽ không công bố tên công ty nếu
> anh/chị chưa đồng ý. Anh/chị có đồng ý không ạ?

*Thanks for 15 minutes. I'm learning how [accounting-service / logistics] firms handle paper and
PDF documents that have no XML. Nothing is for sale today. May I take notes? I won't publish
your company name without your permission.*

Record the consent answer (yes / notes only, no name / no).

## 1. Context (2 minutes)

**Accounting-service firm**

1. > Công ty mình đang làm sổ sách cho khoảng bao nhiêu khách hàng? Bao nhiêu người nhập liệu?

   *How many clients do you keep books for? How many people do data entry?*
2. > Mình dùng phần mềm kế toán nào: MISA, Fast, hay phần mềm khác?

   *Which accounting software: MISA, Fast, other?*

**Forwarder / customs broker**

1. > Mỗi tháng công ty mình khai bao nhiêu tờ khai hải quan? Bao nhiêu người làm chứng từ?

   *How many customs declarations a month? How many people prepare documents?*
2. > Mình khai trên ECUS hay phần mềm nào?

   *ECUS or another declaration tool?*

## 2. The documents, last month (4 minutes)

This section holds **the number that decides our lead family**: the share of pages that have no
XML (`research/GTM_MARKET_CHECK.md` §6). Get a number, even a rough one.

**Accounting-service firm**

3. > Tháng vừa rồi, tổng cộng mình nhận khoảng bao nhiêu chứng từ từ khách hàng?

   *Last month, about how many documents did you receive from clients in total?*
4. > Trong đó bao nhiêu phần trăm là hóa đơn điện tử có XML (tải từ cổng thuế hoặc qua phần
   > mềm), và bao nhiêu phần trăm là giấy, ảnh chụp, PDF không có XML?

   *What share were e-invoices with XML, and what share were paper, photos or PDFs with no XML?*
5. > Những chứng từ không có XML thường là loại gì? (hóa đơn bán lẻ, biên lai, hóa đơn nước
   > ngoài như Google/Facebook/AWS, sao kê ngân hàng, phiếu chi…)

   *What kinds are the non-XML ones? (retail receipts, foreign invoices like Google/Facebook/AWS,
   bank statements, payment slips…)*
6. > Khách gửi cho mình bằng cách nào: Zalo, email, bản giấy, Google Drive?

   *How do clients send them: Zalo, email, paper, Google Drive?*

**Forwarder / customs broker**

3. > Một lô hàng thường có những chứng từ gì từ phía nước ngoài, và bao nhiêu trang?

   *Which foreign documents come with a shipment, and how many pages?*
4. > Chúng đến dưới dạng gì: PDF có chữ, bản scan, ảnh chụp, hay Excel?

   *In what form: text PDF, scan, photo or Excel?*
5. > Bao nhiêu phần trăm lô hàng mình phải gõ tay từ invoice và packing list vào ECUS?

   *For what share of shipments do you key the invoice and packing list into ECUS by hand?*

## 3. The work and its cost (4 minutes)

7. > Lần gần nhất mình nhập một tập chứng từ như vậy, ai làm, và mất bao lâu cho mỗi trang
   > (hoặc mỗi tờ khai)?

   *The last time you keyed a batch like that: who did it, and how long per page (or per
   declaration)?*
8. > Sau khi nhập, ai kiểm tra lại? Kiểm tra bằng cách nào?

   *Who checks the entry afterwards, and how?*
9. > Lần gần nhất có sai sót do nhập tay là khi nào? Chuyện gì đã xảy ra, tốn bao nhiêu thời
   > gian hoặc tiền để sửa?

   *When was the last mistake from manual entry? What happened, and what did fixing it cost?*
   (Forwarder: penalty, delayed clearance, amended declaration.)
10. > Lương tháng của một nhân viên nhập liệu khoảng bao nhiêu? Mùa cao điểm có phải tuyển thêm
    > hoặc làm thêm giờ không?

    *Roughly what does a data-entry staff member earn a month? Do you hire or pay overtime at
    peak (month-end, quarter-end, Tết)?*

## 4. What they tried (2 minutes)

11. > Mình đã từng thử công cụ nào để đọc chứng từ tự động chưa (OCR, tính năng AI trong phần
    > mềm, ChatGPT, dịch vụ thuê ngoài)? Kết quả thế nào, vì sao dùng tiếp hoặc bỏ?

    *Have you tried any tool to read documents automatically (OCR, AI features in the software,
    ChatGPT, outsourcing)? How did it go, and why did you keep or drop it?*
12. > Nếu một công cụ đọc sai số tiền, mình phát hiện ra bằng cách nào?

    *If a tool misread an amount, how would you find out?*

## 5. Short description and reaction (2 minutes)

Only now describe what we do, in two sentences:

> Bên em làm một dịch vụ đọc ảnh hoặc PDF hóa đơn, biên lai và trả về dữ liệu có cấu trúc
> (hoặc file Excel nhập được vào MISA/Fast/ECUS). Điểm khác là độ chính xác được đo công khai
> mỗi 30 phút trên tài liệu có đáp án chính xác, ai cũng kiểm tra lại được.

*We read invoice and receipt images or PDFs and return structured data (or an Excel sheet that
imports into MISA/Fast/ECUS). The difference: accuracy is measured publicly every 30 minutes on
documents with exact answers, and anyone can re-check it.*

13. > Nếu có công cụ như vậy, mình sẽ dùng nó cho loại chứng từ nào trước?

    *Which documents would you use it on first?*
14. > Khách hàng của mình có đồng ý để chứng từ được xử lý bên ngoài công ty không? Có điều kiện
    > gì (máy chủ ở Việt Nam, xóa sau khi xử lý, che thông tin cá nhân)?

    *Would your clients allow their documents to be processed outside your firm? Under what
    conditions (servers in Vietnam, deletion after processing, masking personal data)?*
15. > Hiện mình trả bao nhiêu cho việc nhập liệu, tính theo trang hoặc theo tháng? Ai là người
    > quyết định mua một công cụ như vậy?

    *What do you pay for data entry now, per page or per month? Who decides on buying a tool like
    this?*

Do not quote our planned price unless they ask. If they ask, say it is not set yet and ask what
would make it worth it for them.

## 6. Close and next step (1 minute)

Ask for **one** of these, in this order:

1. > Anh/chị có thể gửi em 20–50 trang chứng từ mẫu (đã che thông tin cá nhân, hoặc chứng từ
   > không có dữ liệu cá nhân) để bên em chạy thử miễn phí và gửi lại kết quả so với bản nhập
   > tay của mình không?

   *Could you send 20–50 sample pages (personal data masked, or documents with none) for a free
   trial run, and we send back results compared with your own manual entry?*
2. > Nếu kết quả tốt, anh/chị có sẵn sàng ký một thư bày tỏ ý định không ràng buộc để tham gia
   > thử nghiệm không? (see [loi-template.md](loi-template.md))

   *If the results are good, would you sign a non-binding letter of intent to pilot?*
3. > Anh/chị có biết công ty nào khác cũng gặp chuyện này mà em có thể hỏi không?

   *Do you know another firm with this problem I could talk to?*

> Em có thể ghi tên công ty mình vào danh sách các công ty đã trao đổi không, hay chỉ ghi chung
> là "một công ty kế toán dịch vụ ở TP.HCM"?

*May I list your company by name among the firms we spoke to, or only as "an accounting-service
firm in HCMC"?*

## What must be true before we say "pilot"

Only promise what exists. As of 2026-12-14:

- The gateway extracts with our two honest miners, which call hosted models (Claude Haiku 5.5,
  DeepSeek). **Pages sent to them leave Vietnam.** The trusted lane (vetted, in-region miners)
  is a plan, not built.
- So a trial uses only documents the firm agrees can be processed that way: B2B trade documents,
  or pages with personal data masked. Say this before they send anything.
- Import sheets for MISA, Fast or ECUS are a plan. For a trial we return JSON and a
  spreadsheet we build by hand from it, and say so.
