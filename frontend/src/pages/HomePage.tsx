import type { FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { IngredientInput } from '../components/IngredientInput'
import { HeroIllustration } from '../components/illustrations'
import { Button, ButtonLink } from '../components/ui/Button'
import { Container } from '../components/ui/Container'
import { Icon, type IconName } from '../components/ui/Icon'
import { NUTRIENTS } from '../lib/nutrients'
import { EMPTY_SEARCH, toSearchParams } from '../lib/recipeSearch'
import { cardClasses, cn } from '../lib/styles'
import { useIngredientList } from '../lib/useIngredientList'

const QUICK_ADD = ['eggs', 'spinach', 'rice', 'tomatoes', 'chickpeas', 'garlic']

const STEPS: { icon: IconName; title: string; text: string }[] = [
  { icon: 'basket', title: 'Add what you have', text: "List the ingredients in your fridge and pantry, even if it's just a few." },
  { icon: 'search', title: 'Discover recipes', text: 'See dishes you can make, and exactly which ingredients you would still need.' },
  { icon: 'chart', title: 'Know your nutrition', text: 'Check calories, protein, carbs, fat and fiber per serving before you cook.' },
]

const FEATURES: { icon: IconName; title: string; text: string; to: string; cta: string; tone: string }[] = [
  {
    icon: 'search',
    title: 'Recipe discovery',
    text: 'Filter by cuisine, diet and preparation time, and see what you already have at a glance.',
    to: '/recipes',
    cta: 'Find recipes',
    tone: 'bg-paprika-50 text-paprika-700',
  },
  {
    icon: 'chart',
    title: 'Nutrition explorer',
    text: 'Understand calories and macronutrients with clear breakdowns and adjustable serving sizes.',
    to: '/nutrition',
    cta: 'Explore nutrition',
    tone: 'bg-herb-50 text-herb-700',
  },
  {
    icon: 'calendar',
    title: 'Weekly meal planner',
    text: 'Plan breakfast, lunch, dinner and snacks for the week ahead in one simple view.',
    to: '/meal-planner',
    cta: 'Plan your week',
    tone: 'bg-saffron-100 text-saffron-800',
  },
]

// General, widely published healthy-plate guidance (not personalised advice).
const HEALTHY_HABITS: { icon: IconName; title: string; text: string }[] = [
  { icon: 'leaf', title: 'Fill up on plants', text: 'Make vegetables and fruit a large part of most meals.' },
  { icon: 'basket', title: 'Choose whole grains', text: 'Brown rice, oats and whole-wheat options keep you fuller for longer.' },
  { icon: 'utensils', title: 'Include protein', text: 'Beans, lentils, eggs, fish, poultry or tofu help balance a meal.' },
  { icon: 'sparkle', title: 'Cook simply', text: 'Cooking at home makes it easier to control salt, sugar and oil.' },
]

export default function HomePage() {
  const navigate = useNavigate()
  const list = useIngredientList()

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const ingredients = list.commitDraft()
    const params = toSearchParams({ ...EMPTY_SEARCH, ingredients })
    navigate(ingredients.length ? `/recipes?${params}` : '/recipes')
  }

  const suggestions = QUICK_ADD.filter((name) => !list.ingredients.includes(name))

  return (
    <>
      <title>Food Intelligence · Cook with what you have</title>

      {/* Hero */}
      <section className="relative overflow-hidden bg-cream-100">
        <div className="absolute -top-32 -left-24 h-80 w-80 rounded-full bg-saffron-100/70" aria-hidden="true" />
        <Container className="relative grid items-center gap-12 py-14 sm:py-20 lg:grid-cols-[1.1fr_0.9fr]">
          <div>
            <p className="inline-flex items-center gap-2 rounded-full bg-white px-3 py-1 text-sm font-semibold text-paprika-700 ring-1 ring-paprika-100">
              <Icon name="sparkle" className="h-4 w-4" />
              Smarter cooking starts at home
            </p>
            <h1 className="mt-5 font-display text-5xl leading-[1.05] font-semibold tracking-tight text-ink-900 sm:text-6xl">
              Cook something good with what you <span className="text-herb-700 italic">already have</span>.
            </h1>
            <p className="mt-5 max-w-xl text-lg text-ink-600">
              Food Intelligence turns the ingredients in your kitchen into recipe ideas, shows the nutrition behind
              every dish and helps you plan your meals for the week.
            </p>

            <form onSubmit={handleSubmit} className={cn(cardClasses, 'mt-8 p-4 sm:p-5')} role="search">
              <IngredientInput
                id="home-ingredients"
                list={list}
                label="What ingredients do you have?"
                size="lg"
              />
              {suggestions.length > 0 && (
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <span className="text-sm text-ink-500">Try:</span>
                  {suggestions.slice(0, 4).map((name) => (
                    <button
                      key={name}
                      type="button"
                      onClick={() => list.add([name])}
                      className="rounded-full bg-cream-100 px-3 py-1 text-sm font-medium text-ink-700 ring-1 ring-ink-200 ring-inset hover:bg-herb-50 hover:text-herb-800"
                      aria-label={`Add ${name}`}
                    >
                      + {name}
                    </button>
                  ))}
                </div>
              )}
              <Button type="submit" variant="accent" size="lg" className="mt-5 w-full sm:w-auto">
                Discover recipes
                <Icon name="arrowRight" />
              </Button>
            </form>
          </div>

          <div className="relative mx-auto w-full max-w-md lg:max-w-none">
            <HeroIllustration className="w-full drop-shadow-sm" />
            <div className="absolute bottom-6 -left-2 hidden rounded-2xl bg-white px-4 py-3 shadow-lg shadow-ink-900/10 sm:block">
              <p className="flex items-center gap-2 text-sm font-semibold text-ink-900">
                <Icon name="check" className="h-4 w-4 text-herb-600" />
                See what you have
              </p>
              <p className="mt-1 flex items-center gap-2 text-sm font-semibold text-ink-900">
                <Icon name="plus" className="h-4 w-4 text-paprika-600" />
                and what you're missing
              </p>
            </div>
          </div>
        </Container>
      </section>

      {/* How it works */}
      <section aria-labelledby="how-heading" className="py-16 sm:py-20">
        <Container>
          <h2 id="how-heading" className="font-display text-3xl font-semibold tracking-tight text-ink-900 sm:text-4xl">
            From fridge to plate in three steps
          </h2>
          <ol className="mt-10 grid gap-6 md:grid-cols-3">
            {STEPS.map((step, index) => (
              <li key={step.title} className={cn(cardClasses, 'relative p-6')}>
                <span className="font-display text-5xl font-semibold text-cream-300" aria-hidden="true">
                  {index + 1}
                </span>
                <span className="absolute top-6 right-6 flex h-11 w-11 items-center justify-center rounded-2xl bg-herb-50 text-herb-700">
                  <Icon name={step.icon} />
                </span>
                <h3 className="mt-3 text-lg font-bold text-ink-900">{step.title}</h3>
                <p className="mt-2 text-ink-600">{step.text}</p>
              </li>
            ))}
          </ol>
        </Container>
      </section>

      {/* Features */}
      <section aria-labelledby="features-heading" className="bg-white py-16 sm:py-20">
        <Container>
          <div className="max-w-2xl">
            <h2 id="features-heading" className="font-display text-3xl font-semibold tracking-tight text-ink-900 sm:text-4xl">
              Everything you need to eat well
            </h2>
            <p className="mt-3 text-lg text-ink-600">Recipe discovery, nutrition and planning, designed to work together.</p>
          </div>
          <div className="mt-10 grid gap-6 md:grid-cols-3">
            {FEATURES.map((feature) => (
              <article key={feature.title} className="flex flex-col rounded-3xl border border-ink-100 bg-cream-50 p-6">
                <span className={cn('flex h-12 w-12 items-center justify-center rounded-2xl', feature.tone)}>
                  <Icon name={feature.icon} className="h-6 w-6" />
                </span>
                <h3 className="mt-5 font-display text-2xl font-semibold text-ink-900">{feature.title}</h3>
                <p className="mt-2 flex-1 text-ink-600">{feature.text}</p>
                <ButtonLink to={feature.to} variant="ghost" className="mt-5 -ml-3 self-start">
                  {feature.cta}
                  <Icon name="arrowRight" className="h-4 w-4" />
                </ButtonLink>
              </article>
            ))}
          </div>
        </Container>
      </section>

      {/* Healthy eating */}
      <section aria-labelledby="healthy-heading" className="py-16 sm:py-20">
        <Container className="grid gap-10 lg:grid-cols-[0.8fr_1.2fr] lg:items-center">
          <div>
            <p className="text-sm font-semibold tracking-wide text-herb-700 uppercase">Healthy eating</p>
            <h2 id="healthy-heading" className="mt-2 font-display text-3xl font-semibold tracking-tight text-ink-900 sm:text-4xl">
              Small habits, better plates
            </h2>
            <p className="mt-3 text-lg text-ink-600">
              Simple, widely recommended principles for balanced everyday meals. These are general tips, not
              personal dietary advice.
            </p>
          </div>
          <ul className="grid gap-4 sm:grid-cols-2">
            {HEALTHY_HABITS.map((habit) => (
              <li key={habit.title} className={cn(cardClasses, 'flex gap-4 p-5')}>
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-herb-50 text-herb-700">
                  <Icon name={habit.icon} />
                </span>
                <div>
                  <h3 className="font-bold text-ink-900">{habit.title}</h3>
                  <p className="mt-1 text-sm text-ink-600">{habit.text}</p>
                </div>
              </li>
            ))}
          </ul>
        </Container>
      </section>

      {/* Nutrition */}
      <section aria-labelledby="nutrition-heading" className="pb-20">
        <Container>
          <div className="overflow-hidden rounded-[2rem] bg-herb-800 px-6 py-12 text-white sm:px-12">
            <div className="grid gap-10 lg:grid-cols-2 lg:items-center">
              <div>
                <p className="text-sm font-semibold tracking-wide text-herb-200 uppercase">Nutrition</p>
                <h2 id="nutrition-heading" className="mt-2 font-display text-3xl font-semibold tracking-tight sm:text-4xl">
                  Know what's on your plate
                </h2>
                <p className="mt-3 text-lg text-herb-100">
                  Every recipe will come with a clear breakdown of the nutrients that matter most, scaled to the
                  number of servings you cook.
                </p>
                <ButtonLink to="/nutrition" variant="secondary" size="lg" className="mt-6">
                  Open the nutrition explorer
                  <Icon name="arrowRight" />
                </ButtonLink>
              </div>
              <ul className="grid gap-3 sm:grid-cols-2">
                {NUTRIENTS.map((nutrient) => (
                  <li key={nutrient.key} className="rounded-2xl bg-white/10 p-4 ring-1 ring-white/15">
                    <p className="flex items-center gap-2 font-semibold">
                      <span className={cn('h-2.5 w-2.5 rounded-full', nutrient.swatch)} aria-hidden="true" />
                      {nutrient.label}
                    </p>
                    <p className="mt-1 text-sm text-herb-100">{nutrient.description}</p>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </Container>
      </section>
    </>
  )
}
