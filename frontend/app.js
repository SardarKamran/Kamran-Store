
let SESSION = localStorage.getItem('session_id') || null;
async function fetchProducts(query=''){
  const res = await fetch('/api/products');
  const products = await res.json();
  const container = document.getElementById('products');
  container.innerHTML = '';
  for(const p of products){
    if(query && !p.name.toLowerCase().includes(query.toLowerCase())) continue;
    const div = document.createElement('div');
    div.className = 'card';
    div.innerHTML = `<img src="${p.image}" alt=""><h4>${p.name}</h4><p>${p.description}</p><div class="meta"><div>$${p.price.toFixed(2)} <small>Stock: ${p.stock}</small></div><button data-id="${p.id}">Add</button></div>`;
    container.appendChild(div);
  }
  document.querySelectorAll('.card button').forEach(b=>b.addEventListener('click', addToCart));
}

async function addToCart(e){
  const id = e.currentTarget.dataset.id;
  const res = await fetch('/api/cart/add', {method:'POST', headers:{'content-type':'application/json'}, body: JSON.stringify({product_id: parseInt(id), quantity: 1, session_id: SESSION})});
  const data = await res.json();
  SESSION = data.session_id;
  localStorage.setItem('session_id', SESSION);
  await updateCartCount();
  e.currentTarget.innerText = 'Added';
  setTimeout(()=> e.currentTarget.innerText = 'Add', 800);
}

async function updateCartCount(){
  if(!SESSION) { document.getElementById('cart-count').innerText = '0'; return; }
  const res = await fetch(`/api/cart/${SESSION}`);
  const items = await res.json();
  const count = items.reduce((s,i)=>s+i.quantity,0);
  document.getElementById('cart-count').innerText = count;
}

async function showCart(){
  if(!SESSION){ alert('Cart is empty'); return; }
  const res = await fetch(`/api/cart/${SESSION}`);
  const items = await res.json();
  const container = document.getElementById('cart-items');
  container.innerHTML = '';
  let total = 0;
  for(const it of items){
    total += it.quantity * it.price;
    const div = document.createElement('div');
    div.className = 'cart-item';
    div.innerHTML = `<img src="${it.image}"><div><strong>${it.name}</strong><div>Qty: ${it.quantity}</div><div>$${(it.price*it.quantity).toFixed(2)}</div></div>`;
    container.appendChild(div);
  }
  document.getElementById('cart-total').innerText = total.toFixed(2);
  document.getElementById('cart-modal').classList.remove('hidden');
}

document.getElementById('view-cart').addEventListener('click', showCart);
document.getElementById('close-cart').addEventListener('click', ()=>document.getElementById('cart-modal').classList.add('hidden'));
document.getElementById('checkout').addEventListener('click', async ()=>{
  if(!SESSION) return alert('Cart empty');
  const res = await fetch('/api/checkout', {method:'POST', headers:{'content-type':'application/json'}, body: JSON.stringify({session_id: SESSION})});
  if(res.status === 200){
    const data = await res.json();
    alert('Order placed. Order ID: ' + data.order_id + '\\nPayment processing...');
    document.getElementById('cart-modal').classList.add('hidden');
    setTimeout(()=>{ checkOrderStatus(data.order_id); }, 3000);
  } else {
    const err = await res.text();
    alert('Checkout failed: ' + err);
  }
});

async function checkOrderStatus(orderId){
  const res = await fetch('/api/order/' + orderId);
  if(res.status !== 200) return;
  const data = await res.json();
  alert('Order ' + orderId + ' status: ' + data.order.status);
  await fetchProducts();
  await updateCartCount();
}

document.getElementById('search').addEventListener('input', (e)=> fetchProducts(e.target.value));

window.onload = async ()=>{ await fetchProducts(); await updateCartCount(); }
