import { Backpack, Footprints, Shirt, ShieldCheck, Truck, Watch } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useApi } from '../../api/useApi'
import { Content, money, Picture } from '../../components/ui'
import { ProductGrid } from '../../components/ProductCard'
import { useStore } from '../../app/store'

const icons = { clothing: Shirt, footwear: Footprints, watches: Watch, 'bags-backpacks': Backpack }

export function Home() {
  const { storeInfo } = useStore()
  const promo = storeInfo?.promotion
  const categories = useApi('/categories')
  const featured = useApi('/products?featured=true&limit=4')
  const trending = useApi('/products?sort=popularity&limit=4')

  return <>
    <section className="shell hero" aria-labelledby="hero-title">
      <div className="hero-copy">
        <span className="hero-kicker"><span /> The everyday outdoor shop</span>
        <h1 id="hero-title">Good gear.<br />Great outdoors<span>.</span></h1>
        <p>Considered essentials for wherever the day takes you. From city streets to the trailhead.</p>
        <div className="hero-actions"><Link className="button lime" to="/shop">Shop the collection</Link><Link className="button hero-secondary" to="/shop/bags-backpacks">Explore bags</Link></div>
      </div>
      <div className="hero-media"><Picture src="/images/hero.jpg" alt="Hiker with a canvas backpack crossing a sandstone landscape" eager /></div>
    </section>

    <section className="shell home-section category-section" aria-labelledby="category-title">
      <div className="section-header"><div><h2 id="category-title">Shop by category</h2><p>Find the right gear for your kind of everyday.</p></div><Link className="text-link" to="/shop">View all products</Link></div>
      <Content request={categories}>{items => <div className="category-grid">{items.map(category => {
        const Icon = icons[category.slug]
        return <Link key={category.id} className="category-card" to={'/shop/' + category.slug}>
          <Picture src={category.image} alt="" /><span>{Icon && <Icon size={20} strokeWidth={1.75} />}{category.name}</span>
        </Link>
      })}</div>}</Content>
    </section>

    <section className="shell home-section" aria-labelledby="featured-title">
      <div className="section-header"><div><h2 id="featured-title">Featured essentials</h2><p>Four picks to wear, carry, and take outside.</p></div><Link className="text-link" to="/shop">Shop all essentials</Link></div>
      <Content request={featured}>{data => data.items.length ? <ProductGrid products={data.items} /> : <p>Featured products are coming soon.</p>}</Content>
    </section>

    {promo && <section className="shell promo">
      <div><h2>Take {promo.kind === 'percent' ? promo.amount + '%' : money(promo.amount, storeInfo.currency)} off.</h2><p>Use <strong>{promo.code}</strong> on an eligible order{promo.minimum ? ' of ' + money(promo.minimum, storeInfo.currency) + ' or more' : ''}.</p></div>
      <Link className="button primary" to="/shop">Explore the shop</Link>
    </section>}

    <section className="shell home-section" aria-labelledby="trending-title">
      <div className="section-header"><div><h2 id="trending-title">Trending now</h2><p>See what’s finding its way into shopping bags.</p></div><Link className="text-link" to="/shop?sort=popularity">Browse trending</Link></div>
      <Content request={trending}>{data => data.items.length ? <ProductGrid products={data.items} /> : <p>Check back for trending gear.</p>}</Content>
    </section>

    <div className="shell store-benefits"><div><Truck size={24} /><div><strong>Shipping</strong><p>See your shipping cost at checkout.</p></div></div><div><ShieldCheck size={24} /><div><strong>Pay on delivery</strong><p>Pay when your order arrives.</p></div></div></div>
  </>
}
